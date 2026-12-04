from pydantic import BaseModel, ConfigDict, Field, field_validator
import re
class VendorRegistration(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    username: str = Field(min_length=3,max_length=100)
    email: str = Field(min_length=5,max_length=255)
    password: str = Field(min_length=12,max_length=72,repr=False)
    full_name: str = Field(min_length=1,max_length=200)
    business_name: str = Field(min_length=1,max_length=255)
    registration_number: str | None = Field(default=None,max_length=100)
    phone: str | None = Field(default=None,max_length=30)
    @field_validator("username","email","full_name","business_name","registration_number","phone",mode="before")
    @classmethod
    def trim(cls,v):
        return v.strip() if isinstance(v,str) else v
    @field_validator("email")
    @classmethod
    def email_shape(cls,v):
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",v): raise ValueError("Invalid email")
        return v
    @field_validator("phone")
    @classmethod
    def phone_shape(cls,v):
        if v is not None and not re.fullmatch(r"\+?[0-9]{7,15}",v): raise ValueError("Invalid phone")
        return v
    @field_validator("password")
    @classmethod
    def password_bytes(cls,v):
        if len(v.encode("utf-8"))>72 or not v.strip(): raise ValueError("Invalid password")
        return v

