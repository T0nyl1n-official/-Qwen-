# -*- coding: utf-8 -*-
"""端到端验证：JWT 认证 / 权限 / 知识库 CRUD / 自学习去重 / 令牌桶限流"""
import json
import sys
import time
import urllib.request
import urllib.error

BASE = "http://127.0.0.1:8000/api"

# 幂等：每次运行使用唯一后缀，避免历史数据导致的重复/冲突
_SUFFIX = str(int(time.time() * 1000))[-6:]


def req(method, path, body=None, token=None):
    url = BASE + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    r.add_header("Content-Type", "application/json")
    if token:
        r.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(r, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8"))
        except Exception:
            return e.code, {}


def check(name, cond, extra=""):
    print(("PASS" if cond else "FAIL") + " | " + name + ((" | " + extra) if extra else ""))
    return cond


ok = True

# 1. 健康检查
s, d = req("GET", "/health")
ok &= check("健康检查", s == 200, f"status={s}")

# 2. admin 登录
s, d = req("POST", "/auth/login", {"username": "admin", "password": "123456"})
ok &= check("admin 登录", s == 200 and bool(d.get("access_token")), f"role={d.get('user', {}).get('role')}")
admin_tok = d.get("access_token", "")
admin_role = d.get("user", {}).get("role", "")
ok &= check("admin 是管理员", admin_role == "admin", f"role={admin_role}")

# 3. testuser 登录
s, d = req("POST", "/auth/login", {"username": "testuser", "password": "123456"})
ok &= check("testuser 登录", s == 200 and bool(d.get("access_token")))
test_tok = d.get("access_token", "")
test_role = d.get("user", {}).get("role", "")
ok &= check("testuser 是非管理员", test_role == "user", f"role={test_role}")

# 4. /me
s, d = req("GET", "/auth/me", token=admin_tok)
ok &= check("admin /me", s == 200 and d.get("username") == "admin")

# 5. 无 token 访问知识库 -> 401
s, d = req("GET", "/knowledge")
ok &= check("未登录访问知识库 401", s == 401, f"status={s} detail={d.get('detail')}")

# 6. 非管理员访问知识库 -> 403
s, d = req("GET", "/knowledge", token=test_tok)
ok &= check("非管理员访问知识库 403", s == 403, f"status={s} detail={d.get('detail')}")

# 7. 管理员访问知识库 -> 200
s, d = req("GET", "/knowledge", token=admin_tok)
ok &= check("管理员访问知识库 200", s == 200 and isinstance(d, list), f"items={len(d) if isinstance(d, list) else '?'}")

# 8. 管理员创建知识条目（全新内容，保证幂等且不与库中数据相似）
_created_id = None
s, d = req("POST", "/knowledge", {
    "title": "随机森林孔隙度预测",
    "category": "方法/算法",
    "content": f"基于随机森林的孔隙度预测模型以测井曲线与地震属性作为输入特征，可在井控稀疏区获得较高预测精度。标记{_SUFFIX}",
}, token=admin_tok)
ok &= check("管理员新建知识", s == 200 and bool(d.get("id")), f"id={d.get('id')}")
if s == 200 and d.get("id"):
    _created_id = d["id"]

# 9. 自学习入库（全新内容 -> 自动分类入库）
_learn_content = "页岩气藏压裂改造后，微地震事件的空间展布可以反映裂缝网络发育范围与复杂程度。"
s, d = req("POST", "/knowledge/learn", {
    "title": "微地震裂缝监测",
    "content": _learn_content,
}, token=admin_tok)
ok &= check("自学习入库", s == 200 and bool(d.get("added")), f"reason={d.get('reason')} category={d.get('category')}")

# 10. 自学习-完全相同内容去重
s, d = req("POST", "/knowledge/learn", {
    "title": "微地震裂缝监测",
    "content": _learn_content,
}, token=admin_tok)
ok &= check("精确去重", s == 200 and not d.get("added") and d.get("reason") == "exact_duplicate",
            f"reason={d.get('reason')}")

# 11. 自学习-相似（改写）内容去重
s, d = req("POST", "/knowledge/learn", {
    "content": "页岩气藏经压裂改造以后，微地震事件的空间分布能够反映裂缝网络发育的范围及其复杂程度。",
}, token=admin_tok)
ok &= check("相似去重", s == 200 and not d.get("added") and d.get("reason") in ("similar_duplicate", "exact_duplicate"),
            f"reason={d.get('reason')}")

# 12. 注册新用户（非法：用户名过短）
s, d = req("POST", "/auth/register", {"username": "ab", "password": "secret123", "confirm_password": "secret123"})
ok &= check("注册-用户名过短被拒", s == 422, f"status={s}")

# 13. 注册新用户（非法：密码过短）
s, d = req("POST", "/auth/register", {"username": "newuser", "password": "123", "confirm_password": "123"})
ok &= check("注册-密码过短被拒", s == 422, f"status={s}")

# 14. 注册新用户（非法：两次密码不一致）
s, d = req("POST", "/auth/register", {"username": "newuser", "password": "secret123", "confirm_password": "secret124"})
ok &= check("注册-密码不一致被拒", s == 422, f"status={s}")

# 15. 注册新用户（合法，唯一用户名保证幂等）
_geo = f"geologist_{_SUFFIX}"
s, d = req("POST", "/auth/register", {"username": _geo, "password": "secret123", "confirm_password": "secret123"})
ok &= check("注册合法用户", s == 200 and d.get("user", {}).get("role") == "user",
            f"role={d.get('user', {}).get('role')}")
geo_tok = d.get("access_token", "")

# 16. 新注册用户访问知识库 -> 403
s, d = req("GET", "/knowledge", token=geo_tok)
ok &= check("新注册用户非管理员 403", s == 403, f"status={s}")

# 17. 管理员更新知识条目
if _created_id:
    s2, d2 = req("PUT", f"/knowledge/{_created_id}", {"category": "储层预测", "title": "储层孔隙度预测(修订)", "content": "更新后的测试内容(修订) " + _SUFFIX}, token=admin_tok)
    ok &= check("管理员更新知识", s2 == 200 and d2.get("title", "").endswith("(修订)"))

# 18. 管理员删除知识条目（删除本次创建的测试条目）
if _created_id:
    s2, d2 = req("DELETE", f"/knowledge/{_created_id}", token=admin_tok)
    ok &= check("管理员删除知识", s2 == 200, f"status={s2}")

# 19. 认证接口令牌桶限流（连续请求触发 429）
import threading
results = []
def hammer():
    s2, d2 = req("POST", "/auth/login", {"username": "admin", "password": "wrongpass"})
    results.append(s2)
threads = [threading.Thread(target=hammer) for _ in range(20)]
for t in threads:
    t.start()
for t in threads:
    t.join()
has_429 = any(r == 429 for r in results)
ok &= check("认证接口令牌桶限流 429", has_429, f"statuses={sorted(set(results))}")

print("\n==== 汇总 ====")
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
