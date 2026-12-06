"""grant_half_gate 的 app 层重导出。

真正实现位于 ``app/modules/发址砍半回滚/grant_half_gate.py``
（任务钉名模块 grant_half_gate.py，落在「发址砍半回滚」特性包内）。
本文件仅为 ``from app.grant_half_gate import ...`` 提供稳定入口。
"""

from app.modules.发址砍半回滚.grant_half_gate import *  # noqa: F401,F403
from app.modules.发址砍半回滚.grant_half_gate import (  # noqa: F401
    模块名,
    错码_未回滚,
    码前缀,
    权威轴,
    袋_OK,
    袋_TORN,
    证态_立,
    证态_清,
    证态_废,
    证态_半,
    牒态_砍,
    砍半闸错,
    闸错字典,
    数据目录,
    库路径,
    夹具根,
    连接,
    确保库表,
    初始化库,
    票据指纹,
    证书验真,
    醒后核残,
    列砍半证,
    取砍半证,
    翻砍半证,
    登记砍半证,
    邻指纹对照,
    清残回滚,
    收半截证归零,
    闸内签发,
    闸态,
    演练备种,
    埋下活牒残,
    制造中途残局,
    注入半截证,
    装载袋,
    袋清单,
    导出砍半世代,
)
