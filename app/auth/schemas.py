from pydantic import BaseModel, EmailStr, Field


class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ForgotPasswordIn(BaseModel):
    email: EmailStr

class ResetPasswordIn(BaseModel):
    token: str
    new_password: str = Field(min_length=8)

class UserOut(BaseModel):
    id: str
    email: str
    is_verified: bool
    created_at: str

class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)