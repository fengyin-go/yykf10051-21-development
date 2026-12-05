"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。

清疏复查查回路由自带 /api 下的独立前缀，必须先于动态资源路由注册，
避免 /api/review-recovery/cases 被 /api/{module}/{entry_id} 抢先匹配。
"""
from app.routers import resource, review

ROUTERS = [review, resource]

__all__ = ["ROUTERS", "resource", "review"]
