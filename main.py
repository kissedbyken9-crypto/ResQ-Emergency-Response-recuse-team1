<<<<<<< HEAD
import os
import math
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Text
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from passlib.context import CryptContext
from jose import JWTError, jwt


# ============================================================
# CONFIGURATION
# ============================================================

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./resq.db")
SECRET_KEY = os.getenv("SECRET_KEY", "CHANGE_THIS_SECRET_KEY_IN_PRODUCTION")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24

# Optional Telegram configuration.
TELEGRAM_BOT_TOKEN = os.getenv("AAHBCvaPiqrMIgfu8Dk13W0b700Mdy8k5fc", "")
TELEGRAM_CHAT_ID = os.getenv("8145643961", "")

FRONTEND_URL = "https://resq-emergency-response1-5jp9.onrender.com"


# ============================================================
# DATABASE
# ============================================================

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()


# ============================================================
# SECURITY
# ============================================================

pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto"
)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")


# ============================================================
# DATABASE MODELS
# ============================================================

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    phone = Column(String(50), nullable=False)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc)
    )


class Emergency(Base):
    __tablename__ = "emergencies"

    id = Column(Integer, primary_key=True, index=True)
    incident_id = Column(String(50), unique=True, index=True, nullable=False)
    user_id = Column(Integer, nullable=False, index=True)
    emergency_type = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    emergency_contact = Column(String(100), nullable=True)
    medical_information = Column(Text, nullable=True)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    status = Column(String(30), default="ACTIVE")
    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc)
    )


Base.metadata.create_all(bind=engine)


# ============================================================
# FASTAPI
# ============================================================

app = FastAPI(
    title="ResQ Emergency Response API",
    description="Emergency SOS and Community Rescue API",
    version="1.0.0"
)


# ============================================================
# CORS
# ============================================================

# IMPORTANT:
# The hosted frontend is a Render Static Site and must be listed here.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        FRONTEND_URL,
        "http://127.0.0.1:5500",
        "http://localhost:5500",
        "http://127.0.0.1:3000",
        "http://localhost:3000",
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# DATABASE DEPENDENCY
# ============================================================

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ============================================================
# REQUEST SCHEMAS
# ============================================================

class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    phone: str = Field(min_length=5, max_length=50)
    password: str = Field(min_length=8, max_length=128)


class EmergencyRequest(BaseModel):
    emergency_type: str = Field(min_length=2, max_length=100)
    description: Optional[str] = None
    emergency_contact: Optional[str] = None
    medical_information: Optional[str] = None
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


# ============================================================
# PASSWORD FUNCTIONS
# ============================================================

def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return pwd_context.verify(plain_password, hashed_password)
    except Exception:
        return False


# ============================================================
# JWT
# ============================================================

def create_access_token(user_id: int) -> str:
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": str(user_id),
        "exp": expire
    }

    return jwt.encode(
        payload,
        SECRET_KEY,
        algorithm=ALGORITHM
    )


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid authentication credentials",
        headers={"WWW-Authenticate": "Bearer"}
    )

    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )

        user_id = payload.get("sub")

        if user_id is None:
            raise credentials_exception

        user_id = int(user_id)

    except (JWTError, ValueError, TypeError):
        raise credentials_exception

    user = db.query(User).filter(User.id == user_id).first()

    if user is None:
        raise credentials_exception

    return user


# ============================================================
# ROOT
# ============================================================

@app.get("/")
def root():
    return {
        "application": "ResQ Emergency Response System",
        "status": "online",
        "version": "1.0.0"
    }


# ============================================================
# REGISTER
# ============================================================

@app.post("/register")
def register(
    request: RegisterRequest,
    db: Session = Depends(get_db)
):
    email = str(request.email).lower().strip()

    existing_user = db.query(User).filter(
        User.email == email
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=400,
            detail="An account with this email already exists."
        )

    user = User(
        name=request.name.strip(),
        email=email,
        phone=request.phone.strip(),
        password_hash=hash_password(request.password)
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return {
        "message": "Account created successfully.",
        "user_id": user.id
    }


# ============================================================
# LOGIN
# ============================================================

@app.post("/login")
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    email = form_data.username.lower().strip()

    user = db.query(User).filter(
        User.email == email
    ).first()

    if not user or not verify_password(
        form_data.password,
        user.password_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    access_token = create_access_token(user.id)

    # This exact response is required by app.js.
    return {
        "access_token": access_token,
        "token_type": "bearer"
    }


# ============================================================
# CURRENT USER
# ============================================================

@app.get("/me")
def me(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "phone": user.phone
    }


# ============================================================
# DISTANCE / MAJOR INCIDENT
# ============================================================

def distance_km(lat1, lon1, lat2, lon2):
    earth_radius = 6371

    lat1 = math.radians(lat1)
    lat2 = math.radians(lat2)

    delta_lat = math.radians(lat2 - lat1)
    delta_lon = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(delta_lon / 2) ** 2
    )

    c = 2 * math.atan2(
        math.sqrt(a),
        math.sqrt(1 - a)
    )

    return earth_radius * c


def detect_major_incident(
    emergency: Emergency,
    db: Session
):
    time_limit = datetime.now(timezone.utc) - timedelta(minutes=10)

    recent_reports = db.query(Emergency).filter(
        Emergency.created_at >= time_limit,
        Emergency.id != emergency.id
    ).all()

    nearby_count = 0

    for report in recent_reports:
        distance = distance_km(
            emergency.latitude,
            emergency.longitude,
            report.latitude,
            report.longitude
        )

        if distance <= 0.5:
            nearby_count += 1

    return nearby_count >= 2


# ============================================================
# TELEGRAM ALERT
# ============================================================

async def send_telegram_alert(message: str):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return

    url = (
        f"https://api.telegram.org/bot"
        f"{TELEGRAM_BOT_TOKEN}/sendMessage"
    )

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                url,
                json={
                    "chat_id": TELEGRAM_CHAT_ID,
                    "text": message
                }
            )

            response.raise_for_status()

    except Exception as error:
        # Telegram failure must not make the emergency API fail.
        print(f"Telegram notification failed: {error}")


# ============================================================
# CREATE EMERGENCY
# ============================================================

@app.post("/emergencies")
async def create_emergency(
    request: EmergencyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    incident_id = (
        "RSQ-"
        + datetime.now(timezone.utc).strftime("%Y%m%d")
        + "-"
        + secrets.token_hex(3).upper()
    )

    emergency = Emergency(
        incident_id=incident_id,
        user_id=user.id,
        emergency_type=request.emergency_type,
        description=request.description,
        emergency_contact=request.emergency_contact,
        medical_information=request.medical_information,
        latitude=request.latitude,
        longitude=request.longitude,
        status="ACTIVE"
    )

    db.add(emergency)
    db.commit()
    db.refresh(emergency)

    major_incident = detect_major_incident(
        emergency,
        db
    )

    telegram_message = (
        "🚨 RESQ EMERGENCY ALERT\n\n"
        f"Incident: {incident_id}\n"
        f"User: {user.name}\n"
        f"Email: {user.email}\n"
        f"Phone: {user.phone}\n"
        f"Type: {emergency.emergency_type}\n"
        f"Description: {emergency.description or 'None'}\n"
        f"Emergency contact: {emergency.emergency_contact or 'None'}\n"
        f"Medical information: "
        f"{emergency.medical_information or 'None'}\n"
        f"Location: {emergency.latitude}, {emergency.longitude}\n"
        f"Major incident detected: "
        f"{'YES' if major_incident else 'NO'}"
    )

    await send_telegram_alert(telegram_message)

    return {
        "message": "Emergency alert submitted.",
        "incident_id": incident_id,
        "major_incident_detected": major_incident,
        "created_at": emergency.created_at.isoformat()
    }


# ============================================================
# USER EMERGENCIES
# ============================================================

@app.get("/my-emergencies")
def get_my_emergencies(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    emergencies = db.query(Emergency).filter(
        Emergency.user_id == user.id
    ).order_by(
        Emergency.created_at.desc()
    ).all()

    return [
        {
            "incident_id": emergency.incident_id,
            "emergency_type": emergency.emergency_type,
            "description": emergency.description,
            "latitude": emergency.latitude,
            "longitude": emergency.longitude,
            "status": emergency.status,
            "created_at": emergency.created_at.isoformat()
        }
        for emergency in emergencies
=======
import os
import math
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Text
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from passlib.context import CryptContext
from jose import JWTError, jwt


# ============================================================
# CONFIGURATION
# ============================================================

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./resq.db")
SECRET_KEY = os.getenv("SECRET_KEY", "CHANGE_THIS_SECRET_KEY_IN_PRODUCTION")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24

# Optional Telegram configuration.
TELEGRAM_BOT_TOKEN = os.getenv("AAHBCvaPiqrMIgfu8Dk13W0b700Mdy8k5fc", "")
TELEGRAM_CHAT_ID = os.getenv("8145643961", "")

FRONTEND_URL = "https://resq-emergency-response3.onrender.com"


# ============================================================
# DATABASE
# ============================================================

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()


# ============================================================
# SECURITY
# ============================================================

pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto"
)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")


# ============================================================
# DATABASE MODELS
# ============================================================

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    phone = Column(String(50), nullable=False)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc)
    )


class Emergency(Base):
    __tablename__ = "emergencies"

    id = Column(Integer, primary_key=True, index=True)
    incident_id = Column(String(50), unique=True, index=True, nullable=False)
    user_id = Column(Integer, nullable=False, index=True)
    emergency_type = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    emergency_contact = Column(String(100), nullable=True)
    medical_information = Column(Text, nullable=True)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    status = Column(String(30), default="ACTIVE")
    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc)
    )


Base.metadata.create_all(bind=engine)


# ============================================================
# FASTAPI
# ============================================================

app = FastAPI(
    title="ResQ Emergency Response API",
    description="Emergency SOS and Community Rescue API",
    version="1.0.0"
)


# ============================================================
# CORS
# ============================================================

# IMPORTANT:
# The hosted frontend is a Render Static Site and must be listed here.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        FRONTEND_URL,
        "http://127.0.0.1:5500",
        "http://localhost:5500",
        "http://127.0.0.1:3000",
        "http://localhost:3000",
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# DATABASE DEPENDENCY
# ============================================================

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ============================================================
# REQUEST SCHEMAS
# ============================================================

class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    phone: str = Field(min_length=5, max_length=50)
    password: str = Field(min_length=8, max_length=128)


class EmergencyRequest(BaseModel):
    emergency_type: str = Field(min_length=2, max_length=100)
    description: Optional[str] = None
    emergency_contact: Optional[str] = None
    medical_information: Optional[str] = None
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


# ============================================================
# PASSWORD FUNCTIONS
# ============================================================

def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return pwd_context.verify(plain_password, hashed_password)
    except Exception:
        return False


# ============================================================
# JWT
# ============================================================

def create_access_token(user_id: int) -> str:
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": str(user_id),
        "exp": expire
    }

    return jwt.encode(
        payload,
        SECRET_KEY,
        algorithm=ALGORITHM
    )


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid authentication credentials",
        headers={"WWW-Authenticate": "Bearer"}
    )

    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )

        user_id = payload.get("sub")

        if user_id is None:
            raise credentials_exception

        user_id = int(user_id)

    except (JWTError, ValueError, TypeError):
        raise credentials_exception

    user = db.query(User).filter(User.id == user_id).first()

    if user is None:
        raise credentials_exception

    return user


# ============================================================
# ROOT
# ============================================================

@app.get("/")
def root():
    return {
        "application": "ResQ Emergency Response System",
        "status": "online",
        "version": "1.0.0"
    }


# ============================================================
# REGISTER
# ============================================================

@app.post("/register")
def register(
    request: RegisterRequest,
    db: Session = Depends(get_db)
):
    email = str(request.email).lower().strip()

    existing_user = db.query(User).filter(
        User.email == email
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=400,
            detail="An account with this email already exists."
        )

    user = User(
        name=request.name.strip(),
        email=email,
        phone=request.phone.strip(),
        password_hash=hash_password(request.password)
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return {
        "message": "Account created successfully.",
        "user_id": user.id
    }


# ============================================================
# LOGIN
# ============================================================

@app.post("/login")
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    email = form_data.username.lower().strip()

    user = db.query(User).filter(
        User.email == email
    ).first()

    if not user or not verify_password(
        form_data.password,
        user.password_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    access_token = create_access_token(user.id)

    # This exact response is required by app.js.
    return {
        "access_token": access_token,
        "token_type": "bearer"
    }


# ============================================================
# CURRENT USER
# ============================================================

@app.get("/me")
def me(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "phone": user.phone
    }


# ============================================================
# DISTANCE / MAJOR INCIDENT
# ============================================================

def distance_km(lat1, lon1, lat2, lon2):
    earth_radius = 6371

    lat1 = math.radians(lat1)
    lat2 = math.radians(lat2)

    delta_lat = math.radians(lat2 - lat1)
    delta_lon = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(delta_lon / 2) ** 2
    )

    c = 2 * math.atan2(
        math.sqrt(a),
        math.sqrt(1 - a)
    )

    return earth_radius * c


def detect_major_incident(
    emergency: Emergency,
    db: Session
):
    time_limit = datetime.now(timezone.utc) - timedelta(minutes=10)

    recent_reports = db.query(Emergency).filter(
        Emergency.created_at >= time_limit,
        Emergency.id != emergency.id
    ).all()

    nearby_count = 0

    for report in recent_reports:
        distance = distance_km(
            emergency.latitude,
            emergency.longitude,
            report.latitude,
            report.longitude
        )

        if distance <= 0.5:
            nearby_count += 1

    return nearby_count >= 2


# ============================================================
# TELEGRAM ALERT
# ============================================================

async def send_telegram_alert(message: str):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return

    url = (
        f"https://api.telegram.org/bot"
        f"{TELEGRAM_BOT_TOKEN}/sendMessage"
    )

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                url,
                json={
                    "chat_id": TELEGRAM_CHAT_ID,
                    "text": message
                }
            )

            response.raise_for_status()

    except Exception as error:
        # Telegram failure must not make the emergency API fail.
        print(f"Telegram notification failed: {error}")


# ============================================================
# CREATE EMERGENCY
# ============================================================

@app.post("/emergencies")
async def create_emergency(
    request: EmergencyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    incident_id = (
        "RSQ-"
        + datetime.now(timezone.utc).strftime("%Y%m%d")
        + "-"
        + secrets.token_hex(3).upper()
    )

    emergency = Emergency(
        incident_id=incident_id,
        user_id=user.id,
        emergency_type=request.emergency_type,
        description=request.description,
        emergency_contact=request.emergency_contact,
        medical_information=request.medical_information,
        latitude=request.latitude,
        longitude=request.longitude,
        status="ACTIVE"
    )

    db.add(emergency)
    db.commit()
    db.refresh(emergency)

    major_incident = detect_major_incident(
        emergency,
        db
    )

    telegram_message = (
        "🚨 RESQ EMERGENCY ALERT\n\n"
        f"Incident: {incident_id}\n"
        f"User: {user.name}\n"
        f"Email: {user.email}\n"
        f"Phone: {user.phone}\n"
        f"Type: {emergency.emergency_type}\n"
        f"Description: {emergency.description or 'None'}\n"
        f"Emergency contact: {emergency.emergency_contact or 'None'}\n"
        f"Medical information: "
        f"{emergency.medical_information or 'None'}\n"
        f"Location: {emergency.latitude}, {emergency.longitude}\n"
        f"Major incident detected: "
        f"{'YES' if major_incident else 'NO'}"
    )

    await send_telegram_alert(telegram_message)

    return {
        "message": "Emergency alert submitted.",
        "incident_id": incident_id,
        "major_incident_detected": major_incident,
        "created_at": emergency.created_at.isoformat()
    }


# ============================================================
# USER EMERGENCIES
# ============================================================

@app.get("/my-emergencies")
def get_my_emergencies(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    emergencies = db.query(Emergency).filter(
        Emergency.user_id == user.id
    ).order_by(
        Emergency.created_at.desc()
    ).all()

    return [
        {
            "incident_id": emergency.incident_id,
            "emergency_type": emergency.emergency_type,
            "description": emergency.description,
            "latitude": emergency.latitude,
            "longitude": emergency.longitude,
            "status": emergency.status,
            "created_at": emergency.created_at.isoformat()
        }
        for emergency in emergencies
>>>>>>> 4fd733af4968dfded5931143b8c49dd665c67084
    ]