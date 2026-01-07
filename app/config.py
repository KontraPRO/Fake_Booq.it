import os

class Config:
    """
    SQLALCHEMY_DATABASE_URI = os.getenv(
        'DATABASE_URL', 
        'postgresql+psycopg://postgres:postgres@db:5432/reservations_v3'
    )
    """
    SQLALCHEMY_DATABASE_URI = 'sqlite:///test.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JWT_PUBLIC_KEY = os.getenv('JWT_PUBLIC_KEY', None)
    LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO').upper()