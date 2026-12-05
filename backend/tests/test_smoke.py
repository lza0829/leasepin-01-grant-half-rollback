from fastapi.testclient import TestClient

from app.main import app


def test_卸净到核位绿():
    with TestClient(app) as client:
        assert client.post("/api/址面卸净").json()["ok"] is True
        assert client.post("/api/开匣划段", json={"段号": "段甲"}).json()["ok"] is True
        assert client.post("/api/塞入发现笺", json={"主机指纹": "机甲"}).json()["ok"] is True
        assert client.post("/api/签发租牒").json()["ok"] is True
        assert client.post("/api/延牒加代").json()["ok"] is True
        k = client.get("/api/址核位").json()
        assert k["核对位"] == "通过"


def test_砍半脏则未齐():
    with TestClient(app) as client:
        client.post("/api/址面卸净")
        client.post("/api/开匣划段", json={"段号": "段甲"})
        client.post("/api/塞入发现笺", json={"主机指纹": "机甲"})
        client.post("/api/签发租牒")
        client.post("/api/发址砍半票")
        k = client.get("/api/址核位").json()
        assert k["核对位"] == "未齐"
        assert k["砍半脏"] is True


def test_列表非空():
    with TestClient(app) as client:
        client.post("/api/址面卸净")
        client.post("/api/开匣划段", json={"段号": "段甲"})
        rows = client.get("/api/列表/网段匣").json()
        assert len(rows) >= 1
