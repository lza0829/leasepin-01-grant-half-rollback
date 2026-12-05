from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app import service

api = APIRouter(prefix="/api")


class 划段体(BaseModel):
    段号: str = Field(default="段甲")


class 发现体(BaseModel):
    主机指纹: str = Field(default="机甲")


@api.get("/址况览")
def 址况览():
    return service.址况览()


@api.get("/列表/{name}")
def 列表(name: str):
    return service.列表(name)


@api.get("/址核位")
def 址核位():
    return service.址核位()


@api.post("/址面卸净")
def 址面卸净():
    return service.址面卸净()


@api.post("/开匣划段")
def 开匣划段(body: 划段体):
    return service.开匣划段(body.段号)


@api.post("/塞入发现笺")
def 塞入发现笺(body: 发现体):
    return service.塞入发现笺(body.主机指纹)


@api.post("/签发租牒")
def 签发租牒():
    return service.签发租牒()


@api.post("/延牒加代")
def 延牒加代():
    return service.延牒加代()


@api.post("/收牒还址")
def 收牒还址():
    return service.收牒还址()


@api.post("/记入争址阱")
def 记入争址阱():
    return service.记入争址阱()


@api.post("/合阱收址")
def 合阱收址():
    return service.合阱收址()


@api.post("/发址砍半票")
def 发址砍半票():
    return service.发址砍半票()
