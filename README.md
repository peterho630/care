# Care

居家照護管理系統。此公開版本只含程式、示範資料與同步助手原始碼，不含正式資料庫或私人部署設定。

## 本機啟動

使用 Python 3.11，在虛擬環境內執行：

```sh
python -m pip install -r requirements.txt
python -m flask --app app shell
```

只在全新的空資料庫，於 Flask shell 執行：

```python
from app import db, seed_data
db.create_all()
seed_data()
exit()
```

再回到終端機設定管理員密碼並啟動：

```sh
python -m flask --app app set-password admin
python app.py
```

預設帳號為 admin，沒有通用初始密碼。勿在既有資料庫使用 init-db，該命令會清除資料。

## Synology / Docker

將 .env.example 複製為 .env，設定獨立產生的 CARE_SECRET_KEY。Compose 使用 18000 連接埠，資料庫位置為 data/care.db。部署前備份資料庫。prepare-synology.ps1 會複製本機資料庫及產生私密設定，請勿公開部署資料夾。

瀏覽器助手預設限本機測試；部署到 NAS 時，請在私人副本調整 manifest.json、service-worker.js 與助手設定中的主機名稱。不要將正式網址、密碼、匯出報表或個人資料提交到公開儲存庫。
