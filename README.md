# boatrace_api

ボートレースの開催情報、出走表、展示、オッズ、公開済みの予測と解説、確定結果を取得する読み取り専用の FastAPI アプリです。大村の仮想購入の判定や収支も参照できます。

## ローカルで起動する

Python 3.13 以上と uv を用意し、リポジトリのルートで実行します。起動と場一覧の取得は MySQL なしで試せます。

```sh
uv sync --frozen
uv run --frozen uvicorn boatrace_api.main:app --app-dir src --reload
```

別のターミナルで、プロセスの状態と全24場の一覧を確認します。

```sh
curl -fsS http://127.0.0.1:8000/api/v1/health
curl -fsS http://127.0.0.1:8000/api/v1/stadiums
```

動作中の API は [Swagger UI](http://127.0.0.1:8000/docs) から試せます。起動前でも [OpenAPI 仕様](docs/openapi.json) を確認できます。

## MySQL に接続する

レースや予測の取得には、収集済みのデータが入った MySQL が必要です。このリポジトリの Docker Compose は API のみを起動します。

[.env.example](.env.example) を参考に、環境変数またはルートの `.env` に接続先を設定し、API を再起動してください。**このリポジトリでは `.env` が Git の除外対象に入っていないため、認証情報をコミットしないでください。**

| 変数 | 設定内容 |
| --- | --- |
| `DB_HOST`、`DB_PORT` | API から到達できるホストとポート。ローカルの MySQL なら例として `127.0.0.1`、`3306` |
| `DB_NAME` | 参照するデータベース名。既定は `boatrace` |
| `DB_USER`、`DB_PASSWORD` | 読み取り専用ユーザーの名前とパスワード |
| `ADOPTED_RUN_ID` | 予測を特定のモデル実行に絞る場合に指定。空欄なら最新の公開済み live 予測を使用 |

Docker で起動する場合は、MySQL が参加している既存の Docker ネットワーク名を `DOCKER_NETWORK` に、そのネットワーク内の MySQL ホスト名を `DB_HOST` に設定します。

```sh
docker compose up --build
```

どちらの起動方法でも、次のリクエストで DB 接続を確認できます。`/ready` は `SELECT 1` の成功時に `data.status` が `ready` になり、接続障害時には HTTP 503 を返します。テーブルやデータの有無は確認しません。

```sh
curl -i http://127.0.0.1:8000/api/v1/ready
```

現時点では認証処理が未実装です。ローカル環境またはアクセスを制限した環境で利用してください。

## レース一覧から予測を取得する

日本時間の開催日を `date` に指定します。以下は大村（場番号24）の例です。`stadium_number` を省略すると全場が対象になります。

```sh
base=http://127.0.0.1:8000/api/v1
curl -fsS "$base/races?date=2026-12-19&stadium_number=24"
```

[一覧のレスポンス例](tests/fixtures/races_list.json) では `data[0].race_id` が `48201` です。実際に返った ID に置き換えてください。

```sh
race_id=48201
curl -fsS "$base/races/$race_id"
curl -fsS "$base/races/$race_id/predictions"
curl -fsS "$base/races/$race_id/odds"
curl -fsS "$base/races/$race_id/result"
```

過去の時点で参照できた情報を調べるには、対応する API に `as_of=2026-12-19T11:36:00Z` のようにタイムゾーン付きの日時を渡します。省略時はリクエスト開始時刻が使われます。未来の日時やタイムゾーンのない日時は HTTP 400 になります。

仮想購入の戦略、判定条件、回収率の計算方法は [大村の仮想購入API](docs/paper.md) を参照してください。

## テスト

```sh
uv run --frozen python -m pytest -q
```

`TEST_DB_NAME` が未設定の場合、DB 結合テストはスキップされます。全件実行するには [CI の設定](.github/workflows/ci.yml) に沿って MySQL 8.0 にテスト専用のデータベースとユーザーを作成し、次のように実行します。

**結合テストはテーブルを削除・再作成します。収集用や本番用のデータベースは指定しないでください。**

```sh
TEST_DB_HOST=127.0.0.1 TEST_DB_PORT=3306 \
TEST_DB_NAME=boatrace_api_test TEST_DB_USER=boatrace_test \
TEST_DB_PASSWORD=boatrace_test uv run --frozen python -m pytest -q
```
