# 链接小工具（Flask）

短链跳转 + 文本/链接生成二维码，SQLite 存储，便于华为云主机部署。

## 上传到云主机后

```bash
cd link-tool   # 解压后的项目目录
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

浏览器访问：`http://<公网IP>:5000`（安全组放行 **TCP 5000**）。

## 生产运行（可选）

```bash
pip install gunicorn
gunicorn -w 2 -b 0.0.0.0:5000 app:app
```

## 环境变量

| 变量 | 说明 |
|------|------|
| `PORT` | 端口，默认 `5000` |
| `FLASK_DEBUG` | `1`/`true` 开启调试（生产勿开） |
| `FLASK_SECRET_KEY` | 生产环境请设置随机密钥 |

数据文件：`data/links.db`（首次运行自动创建）。
