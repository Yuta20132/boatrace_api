# boatrace_api 設計書

**初期設計案｜FastAPI・Python・uv・MySQL・Docker Compose**

## 1. 目的と画面の動き

React・TypeScript・Mantineの画面から、開催一覧、出走表、展示、予測確率、解説、確定結果を参照する。初期版は個人利用の読み取り専用API。学習・推論・LLM生成は別プロセスで完了させる。

1. 一覧で日本時間の開催日と場を選び、各レースの締切、予測の有無、開催状態を表示する。
2. レース詳細を開くと、出走表・展示・上位5組・解説状態をまとめて取得する。
3. 全組番や根拠は選択時に取得する。更新中の解説は同じ予測IDを指定して再取得する。
4. 確定後は結果を別枠に表示し、予測時点の展示や解説を保持する。

## 2. 予測・解説・画面の共通仕様 v1

```mermaid
flowchart TD
  A["crawler・取得履歴と収集データ"] --> B["predictor・締切5分前の予測"]
  B --> C["予測一式と入力の記録"]
  C --> D["agent・根拠を選択"]
  D --> E["検証済みの解説"]
  C --> F["FastAPI"]
  E --> F
  A --> F
  F --> G["React・レース詳細"]
```

大村（24）の通常の6艇レースから始める。以下の例は架空のデータ。日時はUTCのISO 8601、開催日は日本時間の日付。MySQLのBIGINT識別子はJSONでは文字列、艇番は整数、確率は0〜1で渡す。

| キー | 意味 |
|---|---|
| race_id | crawlerの races.id。開催日・場番号・レース番号の組でも検索できる |
| run_id | predictorの学習実行を一意に表す文字列。実験名と実行IDを含める |
| prediction_id | 1レース・1モデル実行・1基準時刻・1入力版に対する不変の予測ID |
| prediction_at_utc | 当時の race_programs.closed_at_utc から5分を引いた入力の基準時刻 |
| published_at_utc | 予測または解説を利用可能にした時刻。基準時刻とは別に記録する |
| analysis_id | 1回の解説を識別するID。必ず1つの prediction_id に対応する |

### データの受け渡し

predictorの初期出力はParquet。連携時に以下のテーブルを追加する案とする。既存の収集用29テーブルにこれらは含まれない。各サービスが自分のテーブルのマイグレーションを管理し、他サービスのテーブルは読み取り専用とする。

| 所有者・追加テーブル | 保存単位と主要列 |
|---|---|
| predictor / prediction_sets | prediction_id を主キーに race_id、run_id、prediction_at_utc、closed_at_utc、input_hash、mode、published_at_utc。race_id・run_id・prediction_at_utc・input_hash・mode で一意 |
| predictor / trifecta_predictions | prediction_id と first_entry・second_entry・third_entry が複合主キー。probability を丸めず保存 |
| predictor / prediction_evidence | prediction_id と evidence_id が複合主キー。metric、entry_number、value、unit、source_table、fetch_id、available_at_utc を保存 |
| agent / race_analyses | analysis_id を主キーに prediction_id、version_key、status、payload、attempts、error_code、published_at_utc。prediction_id・version_key で一意 |

初回はParquetを読む変換処理で組番を検査し、推論時に記録した入力証跡と同時にDBへ保存する。証跡のない既存ファイルは検証用に限定する。1レース120組が揃い、重複・同一艇の繰り返し・非有限値がなく、各確率が0〜1、総和と1との差が1e-6以内なら一括コミットする。

- 予測の入力は source_fetches.available_at_utc がNULLでなく基準時刻以下のものだけ。変更時は新しい prediction_id を発行する。
- 通常画面では mode=live かつ採用中の run_id の公開済み予測を選ぶ。過去データでの再計算は mode=replay として分離する。
- 解説は画面に表示する prediction_id と一致するものだけを返す。解説を待つ間も確率は閲覧できる。
- 同じ時点の画面を再現する場合は、予測と解説それぞれの公開時刻も画面の参照時刻以下に絞る。実際の結果は別に扱う。

## 3. HTTP仕様

ベースパスは `/api/v1`。表のパスはすべてGET。JSONはsnake_caseで統一し、成功時は data と meta、失敗時は error を返す。テスト用の日時やIDは下記の大村12Rの例に統一する。

| パス | 引数・既定値 | 返す内容 |
|---|---|---|
| /stadiums | なし | 場番号、場名の一覧 |
| /races | date 必須、stadium_number 任意 | 指定日の一覧。締切、場、R番号の順。非開催日は空配列 |
| /races/{race_id} | as_of 任意 | 出走表・展示・気象・開催状態・予測の概要・解説状態 |
| /races/{race_id}/predictions | as_of 任意 | その時点で有効な予測ID、基準時刻、状態。未公開なら pending |
| /predictions/{prediction_id} | as_of 任意、limit 既定120、1〜120 | 3連単と各艇の1着確率。上位順に絞っても再正規化しない |
| /predictions/{prediction_id}/analysis | as_of 任意 | 指定予測の公開済み解説または生成状態 |
| /predictions/{prediction_id}/evidence | as_of 任意 | 説明に使った根拠ID、指標、値、単位、艇番、取得時刻 |
| /races/{race_id}/odds | as_of 任意 | 参照時刻までの最新の3連単オッズと更新・取得時刻 |
| /races/{race_id}/result | なし | 確定着順、本番ST、決まり手、払戻、返還。確定前は pending |
| /health | なし | プロセスの稼働状態。DB疎通は次のルートで確認 |
| /ready | なし | DB疎通成功時200、接続失敗時503 |

date は YYYY-MM-DD、stadium_number は1〜24。as_of はタイムゾーン付きISO 8601で未来を拒否し、省略時はリクエスト開始時刻を使う。過去表示では予測・解説・根拠の個別取得にも同じ as_of を引き継ぎ、参照時点で非公開のIDは404にする。結果APIは最新確定情報専用とし、過去表示中は呼ばない。

### レース一覧

```http
GET /api/v1/races?date=2026-12-19&stadium_number=24
```

```json
{
  "data": [
    {"race_id": "48201", "race_date": "2026-12-19", "stadium_number": 24,
     "race_number": 12, "closed_at_utc": "2026-12-19T11:40:00Z",
     "race_status": "open", "prediction_status": "ready"}
  ],
  "meta": {"as_of": "2026-12-19T11:36:00Z", "count": 1}
}
```

### レース詳細の項目

| キー | 形式・意味 | 取得元 |
|---|---|---|
| race | 一覧と同じレース識別情報、タイトル、距離 | races、race_programs |
| entries | 枠順。entry_number、racer_number、racer_name、average_st、exhibition_time_sec、exhibition_st、exhibition_course | race_entries、entry_programs、entry_previews |
| weather | wind_speed_mps、wave_height_cm、water_temperature_c | race_weather の展示段階のみ |
| conditions | is_fixed_entry、has_stabilizer、is_cancelled、withdrawn_entries | race_conditions |
| prediction | prediction_id、run_id、prediction_at_utc、上位5組。未公開ならnull | prediction_sets、trifecta_predictions |
| analysis | status、prediction_id、公開済みならpayloadを含める | race_analyses |
| warnings | 情報の欠損、締切変更、予測の失効理由を表すコードの配列 | APIで判定 |

出走表と展示は画面の参照時刻で取得する。予測後に展示が更新された場合は表示時刻を明示し、解説の根拠には固定済みの prediction_evidence を使う。各艇の展示が未掲載でも出走枠を残し、値はnullにする。

### 3連単の取得例

```http
GET /api/v1/predictions/pred_001?limit=1
```

```json
{
  "data": {
    "race_id": "48201",
    "prediction_id": "pred_001",
    "run_id": "v001_baseline_20261219_010000",
    "prediction_at_utc": "2026-12-19T11:35:00Z",
    "published_at_utc": "2026-12-19T11:35:04Z",
    "first_place_probabilities": [0.52, 0.15, 0.18, 0.08, 0.04, 0.03],
    "trifectas": [{"combination": [1, 3, 2], "probability": 0.084}]
  },
  "meta": {"total": 120, "limit": 1, "as_of": "2026-12-19T11:36:00Z"}
}
```

1着確率の配列は1〜6号艇の順で、全120組から集計する。3連単は確率降順、同率なら組番の辞書順。0.084 は画面上で8.4%と表示する。

### 解説の取得例

```http
GET /api/v1/predictions/pred_001/analysis
```

生成中のレスポンスはHTTP 200とする。

```json
{
  "data": {"prediction_id": "pred_001", "status": "running", "payload": null},
  "meta": {"as_of": "2026-12-19T11:35:08Z", "retry_after_seconds": 5}
}
```

公開後は次のオブジェクトを data に格納し、meta.as_of を添える。

```json
{
  "analysis_id": "ana_001",
  "prediction_id": "pred_001",
  "status": "ready",
  "published_at_utc": "2026-12-19T11:35:12Z",
  "payload": {
    "summary": "3連単の予測確率は1-3-2が最も高く、8.4%です。",
    "observations": [
      {"text": "1号艇の通常展示タイムは6.72秒です。", "evidence_ids": ["e1"]}
    ],
    "limitations": ["独自展示は基準時刻までに確認できませんでした。"]
  }
}
```

## 4. 状態・エラーと画面制御

| 状態 | React側の動き |
|---|---|
| prediction_status=pending | 予測待ち。出走表と展示を先に表示 |
| prediction_status=ready | 通常の確率表示。解説の状態は独立して判定 |
| prediction_status=unavailable | 欠場、中止、締切変更による失効、対象外などの理由を表示し、古い予測を隠す |
| analysis.status=pending / running | 5秒間隔、最大12回。予測IDの変更、画面離脱、締切で停止 |
| analysis.status=ready / fallback | 解説を表示。fallbackは固定ルールによる要約だと明記 |
| analysis.status=failed | 解説のみ利用不可と表示。確率は残す |

予測が未公開なら詳細の analysis はnull。解説行がまだなければ対象予測についてpendingを返す。過去時点の参照ではポーリングしない。状態遷移の履歴がない場合、当時未公開の解説はpendingに統一する。予測状態を判定する対象場・時間帯は運用設定で管理し、対象時間が終了しても未公開ならunavailableとする。

| HTTP | code | 条件 |
|---|---|---|
| 400 | invalid_parameter | 不正な日付、未来のas_of、範囲外のlimit |
| 401 / 403 | unauthorized / forbidden | 未認証または権限不足 |
| 404 | not_found | 存在しないレース、参照できない予測ID |
| 503 | database_unavailable | DBに接続できない場合。空配列として扱わない |

```json
{"error":{"code":"invalid_parameter","message":"limitは1〜120で指定してください。","request_id":"req_001"}}
```

## 5. DB参照と運用

- 収集テーブルの各履歴は fetch_id から source_fetches へ結合する。参照時刻までに公開済みの行を対象とし、同じレース・枠・情報種別の中で available_at_utc 降順、fetch_id 降順の先頭を選ぶ。
- オッズは odds_snapshots から1回分を選び、race_id と fetch_id の両方で trifecta_odds を結合する。異なる時刻の組番を混ぜない。欠測はnull。is_closingを返し、締切後のデータを締切前表示に使わない。
- 結果と払戻は race_results、entry_results、payouts の同じ確定版を表示する。返還対象は refund_entries を参照し、同着で複数の組番があれば全件保持する。
- 採用モデルの予測を基準時刻、公開時刻、IDの降順で選び、解説は同じ予測IDかつ採用版の行を読む。締切変更や欠場の判明後は古い条件の予測を失効させる。
- 一覧は対象レースIDで一括取得する。各行で120組を展開しない。キャッシュする場合は予測ID、解説版、参照時刻を区別し、開催条件の変更で無効化する。
- FastAPIは専用のSELECT権限で接続する。ミニPCのLAN・Tailscale内での個人利用を想定し、フロントと同一オリジンの認証済みセッションを使う。DB認証情報、内部例外、LLMキーはJSONに含めない。

## 6. FastAPIの実装構成

Python 3.13、uv、Docker Composeを採用する。ASGIサーバーはUvicorn、入出力はPydantic、設定はpydantic-settingsで管理する。DBはSQLAlchemy 2系とPyMySQLを使用する。

```text
boatrace_api/
├── AGENTS.md
├── README.md
├── Dockerfile
├── docker-compose.yaml
├── pyproject.toml
├── uv.lock
├── .env.example
├── src/boatrace_api/
│   ├── __init__.py
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── dependencies.py
│   ├── errors.py
│   ├── routers/
│   │   ├── races.py
│   │   ├── predictions.py
│   │   ├── analyses.py
│   │   ├── evidence.py
│   │   ├── odds.py
│   │   ├── results.py
│   │   ├── stadiums.py
│   │   └── health.py
│   ├── schemas/{common,race,prediction,analysis,odds,result}.py
│   ├── repositories/{races,predictions,analyses,odds,results}.py
│   └── services/{race_detail,prediction_eligibility}.py
├── docs/openapi.json
└── tests/{api,repositories,services,fixtures}/
```

中括弧は同じ階層のファイルをまとめた表記。

| モジュール | 責務 |
|---|---|
| main.py | FastAPIアプリを生成し、各APIRouterを /api/v1 へ登録する。例外ハンドラーとDB接続の終了処理も登録する |
| dependencies.py | Dependsで認証、リクエストの参照時刻、DBセッションを注入する |
| routers | パス・クエリ引数を検証してサービスを呼ぶ。response_modelで公開項目を固定する |
| schemas | data・meta・errorの型、日時表記、IDの文字列化、null可否を定義する |
| repositories | プレースホルダーを使ったSQLで一括取得する。複合キーは全列で結合する |
| services | 複数の取得結果の統合、予測の失効判定、状態と警告の組み立てを行う |
| errors.py | RequestValidationErrorをHTTP 400のinvalid_parameterに変換し、認証・未検出・DB障害も第4章の形式に揃える |

### DB接続とAPI契約

- 同期ドライバーを使うため、DBにアクセスするルートは同期関数（def）で実装する。プロセス単位でEngineを作り、リクエスト単位でSessionを開いて終了時に閉じる。複数リクエストでSessionを共有しない。
- 共有ネットワーク内の接続先は shared-mysql:3306。DB_HOST、DB_PORT、DB_NAME、DB_USER、DB_PASSWORDを環境変数から取得する。API起動時に収集用テーブルの作成やマイグレーションを実行しない。
- OpenAPIに第4章のエラー応答を明記し、入力エラーの仕様が400に揃っていることをテストする。開発時は /docs で確認し、/openapi.json の内容を docs/openapi.json として保存する。Reactの型生成と契約テストには同じ定義を使う。
- APIは参照処理に専念する。predictorとagentは別コンテナで起動し、リクエスト内で推論や解説の再生成を行わない。

### 開発用の起動例

Dockerfileでuvを導入し、作業ディレクトリにpyproject.toml、uv.lock、src、testsを配置する。開発イメージにはpytestとHTTPXを含める。Composeのapiサービスは以下のコマンドを使い、ホストの127.0.0.1:8000に公開する想定。

```yaml
command: ["uv", "run", "--frozen", "uvicorn", "boatrace_api.main:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]
```

```bash
docker compose up -d --build api
curl -fsS http://127.0.0.1:8000/api/v1/health
curl -fsS http://127.0.0.1:8000/api/v1/ready
mkdir -p docs
curl -fsS http://127.0.0.1:8000/openapi.json -o docs/openapi.json
docker compose run --rm -e APP_ENV=test api uv run --frozen pytest -q
```

テストではFastAPIのTestClientとdependency_overridesを使い、認証・時計・DBを差し替える。テスト専用DBの設定がない場合はDB統合テストを停止し、共有DBには接続しない。各テスト後に依存関係の上書きを解除する。

## 7. 実装順とテスト

- [ ] Phase 1　OpenAPIとJSON fixtureを先に定義し、ReactのモックとpytestのAPIテストで共有する。
- [ ] Phase 2　一覧・詳細を実装する。非開催日、展示未掲載、開催日とUTCの日付が異なるケースを検証する。
- [ ] Phase 3　予測と解説を結合する。予測更新後に旧IDの解説が表示されず、生成失敗時も確率を返せることを確認する。
- [ ] Phase 4　オッズ・結果を追加する。取得時刻の混在、同着、欠場、返還、中止、締切変更をテストする。
- [ ] Phase 5　認証、DB障害、一覧のSQL発行回数、レスポンス時間、ログの機密情報を確認してミニPCに配置する。
