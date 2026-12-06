from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app import service

api = APIRouter(prefix="/api")


class 划段体(BaseModel):
    段号: str = Field(default="段甲")


class 发现体(BaseModel):
    主机指纹: str = Field(default="机甲")


class 清残体(BaseModel):
    证号: str | None = None
    段号: str | None = None
    笺号: str | None = None
    票据指纹: str | None = None
    邻证号: str | None = None


class 邻对照体(BaseModel):
    本段证号: str
    邻证号: str | None = None
    邻段号: str | None = None
    邻主机指纹: str | None = None
    邻票据: str | None = None


class 装袋体(BaseModel):
    袋名: str = Field(default="bag_cut_ok")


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


# ---------------- 发址砍半回滚闸（grant_half_gate） ----------------

@api.get("/砍半闸态")
def 砍半闸态():
    return service.砍半闸态()


@api.get("/砍半证/列表")
def 砍半证列表():
    return service.砍半证列表()


@api.get("/砍半证/详情")
def 砍半证详情(证号: str):
    return service.砍半证详情(证号)


@api.get("/砍半证/翻页")
def 砍半证翻页(证号: str | None = None, 方向: str = "下"):
    return service.砍半证翻页(证号, 方向)


@api.post("/砍半证/核残")
def 砍半证核残():
    return service.砍半核残()


@api.post("/砍半证/清残")
def 砍半证清残(body: 清残体):
    return service.砍半清残(body.model_dump())


@api.post("/砍半证/收半截")
def 砍半证收半截():
    return service.砍半收半截()


@api.post("/砍半证/邻对照")
def 砍半证邻对照(body: 邻对照体):
    return service.砍半邻对照(body.model_dump())


@api.get("/砍半证/导出世代")
def 砍半证导出世代():
    return service.导出砍半世代()


@api.post("/砍半证/装袋")
def 砍半证装袋(body: 装袋体):
    return service.砍半装袋(body.袋名)
