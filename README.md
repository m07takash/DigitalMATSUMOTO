**日本語** | **[English](README.en.md)**

# Digital MATSUMOTO

<details>
<summary><strong>📑 目次（クリックで展開）</strong></summary>

- [はじめに](#はじめに)
- [本プログラム開発においてこだわっていること](#本プログラム開発においてこだわっていること)
- [参考ドキュメント](#参考ドキュメント)
- [アーキテクチャ概要](#アーキテクチャ概要)
- [主要モジュール](#主要モジュール)
- [ディレクトリ構造](#ディレクトリ構造)
- [環境構築・インストレーション](#環境構築インストレーション)
  - [前提条件](#前提条件)
  - [1. リポジトリの取得](#1-リポジトリの取得)
  - [2. Dockerイメージのビルド](#2-dockerイメージのビルド)
  - [3. コンテナの起動](#3-コンテナの起動)
  - [4. 設定ファイルの作成（system.env / setting.yaml）](#4-設定ファイルの作成systemenv--settingyaml)
  - [5. アプリケーションの起動（コンテナ内で実行）](#5-アプリケーションの起動コンテナ内で実行)
  - [6. 動作確認](#6-動作確認)
  - [7. Nginx リバースプロキシの設定（本番環境向け）](#7-nginx-リバースプロキシの設定本番環境向け)
  - [8. 閉域ネットワーク（Azure）への構築](#8-閉域ネットワークazureへの構築)
- [セットアップガイド](#セットアップガイド)
  - [マスターデータの設定](#マスターデータの設定)
  - [会話履歴の保存バックエンド](#会話履歴の保存バックエンド)
  - [RAGデータの設定](#ragデータの設定)
  - [エージェントの設定](#エージェントの設定)
  - [プラクティスの設定](#プラクティスの設定)
  - [Web検索の設定](#web検索の設定)
  - [ツールプラグインシステム（SKILL / Tool / Slash Command）](#ツールプラグインシステムskill--tool--slash-command)
  - [引用付与（Citation Injection）](#引用付与citation-injection)
  - [URL自動取得（添付ファイル化）](#url自動取得添付ファイル化)
  - [ユーザーメモリ（階層的ユーザー理解）](#ユーザーメモリ階層的ユーザー理解)
  - [バックグラウンドジョブの管理](#バックグラウンドジョブの管理)
  - [起動方法](#起動方法)
- [Knowledge Explorer](#knowledge-explorer)
  - [データソースの選択](#データソースの選択)
  - [1. Overall](#1-overall)
  - [2. Trend（旧 時系列分析）](#2-trend旧-時系列分析)
  - [3. Topic（旧 感度分析）](#3-topic旧-感度分析)
  - [4. Ask Agent](#4-ask-agent)
  - [PageIndex](#pageindex)
  - [エクスポート・レポート](#エクスポートレポート)
  - [セッション管理](#セッション管理)
- [User Memory Explorer](#user-memory-explorer)
- [Performance Explorer](#performance-explorer)
  - [データソース (PG → ライブ → アーカイブの優先順)](#データソース-pg--ライブ--アーカイブの優先順)
  - [Tab 1: Overview](#tab-1-overview)
  - [Tab 2: Knowledge / Book Utilization](#tab-2-knowledge--book-utilization)
  - [Chat の Analytics Results との連携](#chat-の-analytics-results-との連携)
- [Chat タブのその他の機能](#chat-タブのその他の機能)
  - [Detail Information タブ構成](#detail-information-タブ構成)
  - [セッションサマリー（ユーザー定義のセッション状態文書）](#セッションサマリーユーザー定義のセッション状態文書)
  - [Compare Agent — Knowledge/Book 除外によるリグレッションテスト](#compare-agent--knowledgebook-除外によるリグレッションテスト)
  - [下書きモード (chat_input)](#下書きモード-chat_input)
  - [フィードバック（回答への評価・コメントの記録）](#フィードバック回答への評価コメントの記録)
- [Batch Test（一括 Q&A 評価）](#batch-test一括-qa-評価)
  - [入力 Excel フォーマット](#入力-excel-フォーマット)
  - [出力 Excel フォーマット](#出力-excel-フォーマット)
  - [主要機能](#主要機能)
  - [Result Analysis（即表示）](#result-analysis即表示)
  - [LLM 評価（オンデマンド）](#llm-評価オンデマンド)
  - [内部実装メモ](#内部実装メモ)
- [Evaluation](#evaluation)
  - [プラグインアーキテクチャ](#プラグインアーキテクチャ)
  - [UI フロー](#ui-フロー)
  - [PersonalEvaluation プラグイン](#personalevaluation-プラグイン)
  - [新評価の追加](#新評価の追加)
- [API リファレンス](#api-リファレンス)
  - [エンドポイント一覧](#エンドポイント一覧)
  - [POST /run — メッセージ送信](#post-run--メッセージ送信)
  - [添付ファイル（`attachments` / `attachment_urls` / `/run_multipart`）](#添付ファイルattachments--attachment_urls--run_multipart)
  - [セッションサマリー API（`/sessions/{id}/summary` / `/session_summary_presets`）](#セッションサマリー-apisessionsidsummary--session_summary_presets)
  - [実行例](#実行例)
  - [LINE 連携での利用例](#line-連携での利用例)

</details>

## はじめに

本PGはApache2.0Licenceで公開しており、商用利用を認めています。
ただし、本PGを用いたユーザー側での活動に対して、開発者は一切の責任を負いませんので、あくまで御自身の責任においてPGを利用してください。

本PGはビジネスのシーンで活用されたことがありますが、
あくまで研究もしくはPoCを目的として開発を行っており、開発者の任意のタイミングでプログラムの更新が行われます。
実際のビジネスで用いる場合、Apache2.0のライセンスを遵守いただきながら、御自身の判断と責任において最適なシステム環境で構築・運用いただくことを推奨します。

> **ご利用前に：API キーと利用料について**
>
> - 本PGは、回答の生成や知識の取り込みに外部の LLM の API を使います。**同梱のサンプルエージェントを試す場合も含め、チャットには LLM の API キーが必要です**（キーが無いとエージェントは回答できません）。必要なキーは「環境構築・インストレーション」の「前提条件」を参照してください。
> - **API の利用料（トークン課金）は利用者の負担です。** 主に次の場面でかかります。
>   - **RAG の展開**（WebUI の Update RAG Data）：知識をベクトル化する埋め込みの作成。初回は全件、2回目以降は内容が変わったデータの分です。グラフRAGを LLM で抽出する場合（レーンB）は、その LLM の呼び出しもかかります。
>   - **チャット**：1回の質問ごとに、回答を作るメインの LLM に加えて、知識検索のための埋め込みと、Thinking・RAG クエリ生成・メタ検索・ダイジェストなどの補助の LLM 呼び出しが走ります。設定によっては1ターンで何度も LLM を呼びます。Web 検索を使う場合は、検索 API の利用料もかかります。
>   - そのほか、ユーザーメモリの更新、分析（Analytics）、スケジュールジョブなど、LLM を呼ぶ機能を使うたびにかかります。
> - 1ターンで使ったトークンは、チャットの **Detail Information** の Token Usage で確認できます。料金は各提供元の料金表に従います。利用上限の設定など、費用の管理は各提供元の管理画面で行ってください。

Digital MATSUMOTO lab合同会社

## 本プログラム開発においてこだわっていること

- 作業効率化ではなく、人間の知識をAIが再現できるかが主目的
- 知識の貢献などを観察できるようにする
- 自律化は目的としない。AIを使いながらヒト自身も成長できるかが命題
- 特定のLLMに依存しない
- コンテキストデザインをこだわって作る
- LangChainやllama indexのようなライブラリを使わない（LLMのAPIを裸の状態で叩く）
- 個人の環境でも動くような構成

## 参考ドキュメント

本プログラムの考え方と、この README より詳しい構築・作成の手順は、次のドキュメントにまとめています。

- [概要とアーキテクチャの説明](docs/Overview_of_DigitalMATSUMOTO.pdf)
- [機能一覧（概念レベル）](docs/FEATURE_LIST.md)
- [ナレッジグラフの書き方ガイド](docs/KNOWLEDGE_GRAPH_GUIDE.md) — グラフRAG に入れるグラフを、欲しい知識が検索で引ける形に書くための指針
- [ナレッジグラフ作成スキル](docs/SKILL_KNOWLEDGE_GRAPH.md) — 文章や表から、グラフRAG にそのまま取り込める JSON（三つ組とノードの属性）を LLM に作らせるためのスキル定義
- [NGINX セットアップ手順](docs/SETUP_NGINX.md) — コンテナを HTTPS（Let's Encrypt）で外部に公開するためのリバースプロキシの設定
- [PostgreSQL セットアップ手順（Docker環境）](docs/SETUP_POSTGRESQL.md) / [Azure PostgreSQL セットアップ手順](docs/SETUP_POSTGRESQL_AZURE.md) — 会話履歴や分析に使うデータベースをゼロから作る手順
- [閉域ネットワーク（Azure）への Docker イメージ移行手順](docs/SETUP_OFFLINE_DOCKER.md) — pip / Git / apt が使えない環境へ、ビルド済みのイメージを持ち込む手順

スキル定義以外には英語版（`*.en.md`）があります。

## アーキテクチャ概要

この章では、本プログラムが何のために作られているか（概念モデル）と、それをどの部品で実現しているか（技術構成）を説明します。各モジュールの役割は次の「主要モジュール」、ファイルの置き場所は「ディレクトリ構造」を参照してください。

**1ターンの処理の流れ**（WebUI のチャットと API の `/run` は同じ経路を通ります）:

1. **受付** — セッションをロックし、同じセッションでの二重実行を防ぎます。
2. **Thinking**（有効なとき）— 質問を分析し、使うプラクティス（Habit）・Book・Web 検索・SKILL などの実行設定を決めます。
3. **BEFORE の SKILL** — 回答の前に動くツールです。Web 検索結果などを参考情報として入力に差し込みます。
4. **プラクティスのチェーン** — プラクティスに書かれたステップを順に実行します。LLM のステップでは次のことを行います。
   - Web 検索（有効なとき）、RAG クエリ生成とメタ検索（並列）、知識の検索（Knowledge / Book。Vector・Graph・PageIndex）
   - プロンプトの組み立て。セッションサマリー → 対話相手についての情報（ユーザーメモリ） → 知識 → プロンプトテンプレート → ユーザー入力 → シチュエーション の順に並べます。人格はシステムプロンプト、過去の会話はメモリとして渡します
   - メイン LLM の実行と、引用付与（Citation Injection）
   - 履歴への保存。会話ダイジェストはバックグラウンドで作り、PostgreSQL が設定されていれば分析ミラーへも書き出します
5. **AFTER の SKILL** — 回答の後に動くツールです（翻訳・感情スコアなど）。結果は本文とは別に保存し、表示するときに連結します。
6. **ロックの解除** — 最後のステップの保存が終わったところでセッションを解放します。

各ターンで LLM に渡した入力・参照した知識・トークンは、チャットの **Detail Information** と **Analytics Results** で確かめられます。

### 概念モデル：Original / AI / User の三者循環

本プログラムの基本思想は「オリジナル（リアル松本）」「デジタルツインAI（デジタルMATSUMOTO）」「ユーザー（リアル松本自身または対話相手）」の**三者が相互に理解し合いながら成長する循環**を作ることです。以下の技術構成はこの循環を実装するための手段として設計されています。

```
リアル松本(Original)  ⇄  デジタルMATSUMOTO(AI)  ⇄  リアル松本(User)
```

四方向の相互作用がこの循環を駆動します：

- **Original → AI**：AIにジブンらしい知識（Personality / Knowledge / Habit）を与える
- **AI → Original**：AIから本来の自分を想い出す（自己理解の鏡としてのAI）
- **User → AI**：AIと対話して何かを成し遂げる（実務や創作の共同作業）
- **AI → User**：AIから今の自分を内省する（User Memory / Feedback による気付き）

これらすべての相互作用は「**Respect（相手を尊重する姿勢）**」に貫かれ、「**Growth Management（成長の管理）**」によって長期的な循環として維持されます。単なる作業効率化ツールではなく、ヒトとAIが共に成長するための共育環境を目指しています。詳細は [概要とアーキテクチャの説明](docs/Overview_of_DigitalMATSUMOTO.pdf) を参照してください。

### 技術構成

```
[Streamlit UI / FastAPI / Jupyter Notebook]
          |
   DigiM_Execute.py        # 実行オーケストレーション
          |
   DigiM_Agent.py          # エージェント呼出
   DigiM_Context.py        # コンテキスト生成・RAGクエリ
   DigiM_Session.py        # セッション・履歴管理
          |
   DigiM_FoundationModel.py  # LLM抽象化レイヤー
   DigiM_Tool.py             # ツール(定義された関数)
          |
[GPT / Gemini / Claude / Grok]
```

エージェントの設定（人格・使用LLM・知識）は `user/common/agent/*.json` で管理し、
コンテキストはプロンプトテンプレート（`user/common/mst/prompt_templates.json`）と
RAG（ChromaDB）を組み合わせて動的に生成します。

## 主要モジュール

| モジュール | 役割 |
|-----------|------|
| `DigiM_Execute.py` | メイン実行エンジン |
| `DigiM_Session.py` | セッション・チャット履歴管理（保存バックエンドを `DigiM_SessionStore` に委譲） |
| `DigiM_SessionStore.py` | チャット履歴の保存バックエンド抽象化（`JSON` / `PostgreSQL` / `CosmosDB` を `setting.yaml` の `SESSION_STORE_METHOD` で切替） |
| `DigiM_HistoryArchive.py` | 会話履歴の退避・削除・復元と、分析ミラーの退避テーブルへの複製（JSON / PostgreSQL / CosmosDB。WebUI・CLI・スケジューラ・API から共通に呼ぶ） |
| `DigiM_MstStore.py` | マスタデータ（`user/common/mst/` の10ファイル）の保存バックエンド抽象化（`JSON` / `PostgreSQL` を `setting.yaml` の `MST_STORE_METHOD` で一括切替） |
| `DigiM_Context.py` | コンテキスト生成・RAG処理 |
| `DigiM_FoundationModel.py` | LLM抽象化（マルチLLM対応） |
| `DigiM_Agent.py` | エージェント設定管理（テンプレート + persona上書き対応） |
| `DigiM_AgentPersona.py` | エージェントペルソナのマスタ（Excel/RDB） |
| `DigiM_Auth.py` | ログインユーザーマスタ（JSON / RDB バックエンド切替） |
| `DigiM_Roles.py` | ロールマスター（グループごとの `Allowed` / `Defaults` / `Agent`）をユーザーに重ねる・検査する |
| `DigiM_Tool.py` | ツール群（分析・履歴操作・ペルソナ統合等） |
| `DigiM_Util.py` | 共通関数 |
| `DigiM_Notion.py` | Notion API連携 |
| `WebDigiMatsuAgent.py` | WebUI画面 |
| `DigiM_API.py` | FastAPI エンドポイント |
| `DigiM_DB_Export.py` | PostgreSQLエクスポート・ベクトル化 |
| `DigiM_VAnalytics.py` | 知識活用分析 |
| `DigiM_Guardrail.py` | Web検索APIへの送信直前で秘匿情報（APIキー/PII等）をマスク・遮断するガードレール |
| `DigiM_Graph.py` | GraphRAG（純構造の知識グラフ: 取込・エンティティ解決・経路+近傍検索・利用分析） |
| `DigiM_GraphDraft.py` | Knowledge Explorer の Add graph（ノードとエッジをまとめて下書き・LLM で下書き・グラフコードの表示・Save Graph で保存） |
| `DigiM_GraphBuilder.py` | 知識グラフの取込バッチCLI（mapping.json / dictionary.json から graph.json を生成） |
| `DigiM_GraphUtility.py` | Graph Utility の描画（決定的レイアウトのSVG・検索/生成ビュー・テーブル） |
| `DigiM_GeneFeedback.py` | ユーザーフィードバック（CSV/Notion保存） |
| `DigiM_AgentMaintenance.py` | WebUI のエージェント編集（Agent Maintenance）の検査・保存・バックアップ |
| `DigiM_UserMemory.py` | ユーザーメモリ（History/Nowaday/Persona）のストレージ抽象化（Excel/Notion/RDB） |
| `DigiM_UserMemorySetting.py` | ユーザーメモリのOn/Off2階層解決（ユーザーマスタ/システム）。Layersは `users.json` の `Allowed["User Memory Layers"]` に保存 |
| `DigiM_UserMemoryBuilder.py` | 「対話相手についての情報」コンテキスト合成（Knowledgeより前にプロンプト挿入）。HistoryはMeCab×タグ×時間ハイブリッド検索 |
| `DigiM_Scheduler.py` | バックグラウンドスケジューラ（APScheduler / 複数ジョブ対応 / 再起動なしReload可能） |
| `DigiM_ScheduledJobs.py` | スケジュールジョブのマスタCRUD（`user/common/mst/scheduled_jobs.json`の読み書き・実行結果記録） |
| `DigiM_GeneUserMemory.py` | ユーザーメモリの生成・差分マージ・自動承認・検証ループ更新・既存レコードへの感情/Big5バックフィル（CLI付き） |
| `DigiM_UserMemoryExplorer.py` | User Memory Explorer のバックエンド（コホート絞り込み・3層集計・関心トピック変遷・対話用コンテキスト合成） |
| `DigiM_PerformanceExplorer.py` | Performance Explorer（User セクションと Agent セクションの Summary）のバックエンド（分析データ退避テーブルの読み込み・キーワード抽出・クラスター分析・知識活用度の集計・達成度の採点と保存・ステップ別の時間とトークンの集計） |
| `DigiM_GeneUserDialog.py` | （Deprecated）旧ユーザー対話保存。`DigiM_GeneUserMemory.py` への後方互換シム |
| `DigiM_SupportEval.py` | サポートエージェントのパフォーマンス評価 |
| `DigiM_Benchmark.py` | サポートエージェントの速度・出力比較ベンチマーク（CLI） |
| `DigiM_JobRegistry.py` | バックグラウンドスレッドの登録・キャンセル（UIからの停止用） |
| `DigiM_UrlFetch.py` | チャット入力中のhttp(s)リンク自動取得（サブページクロール対応） |

## ディレクトリ構造

```
DigitalMATSUMOTO/
├── user/
│   ├── common/
│   │   ├── agent/                # エージェント設定JSON
│   │   ├── agent/persona_data/   # エージェントペルソナのxlsx（複数ペルソナ並列実行用）
│   │   ├── practice/             # プラクティス設定JSON
│   │   ├── tool/                 # ツールプラグイン(.py、自動ロード) — Tool/SKILLを足したい時はここに.pyを置く
│   │   ├── mst/                  # マスターデータ（ユーザー・RAG・プロンプト等）
│   │   ├── rag/chromadb/         # ベクトルDB（ChromaDB）
│   │   ├── rag/pages/            # ページインデックスRAG（.md + _index.json）
│   │   ├── csv/                  # RAG用CSVデータ
│   │   ├── csv/pageindex/        # Excel入力のページインデックス（Excel + 個別本文ファイル）
│   │   ├── analytics/knowledge_explorer/ # Knowledge Explorer の保存セッション
│   │   ├── user_memory/          # ユーザーメモリ（history/nowaday/persona.xlsx 等の保存先）
│   │   └── temp/                 # チャット添付・URL取得等の一時ファイル
│   ├── session*/                 # セッションデータ（チャット履歴）
│   └── archive/                  # セッションアーカイブ（ZIP）
├── test/                         # ベンチマーク・評価入出力（questions.xlsx 等）
├── setting.yaml                  # フォルダパス等のシステム設定（要作成／gitignore）
├── setting.yaml_sample           # 同テンプレート
├── system.env                    # APIキー等の環境変数（要作成／gitignore）
├── system.env_sample             # 同テンプレート
├── startup.sh                    # サービス起動スクリプト（要作成／gitignore）
├── startup.sh_sample             # 同テンプレート
├── entrypoint.sh                 # コンテナのCMD。待機して手順を案内するだけ
├── requirements.txt              # Pythonパッケージ一覧
├── .dockerignore                 # 設定ファイル・セッションをイメージから除外
└── Dockerfile                    # Dockerビルド定義
```

## 環境構築・インストレーション

Docker のコンテナの中で動かします。手順 1〜6 で、ブラウザから WebUI を使えるところまで進みます。7 と 8 は必要な環境でだけ行います。

| 手順 | 内容 | 必要な場面 |
|---|---|---|
| 前提条件 | Docker と LLM の API キー | 必須 |
| 1〜3 | リポジトリの取得、イメージのビルド、コンテナの起動 | 必須 |
| 4 | 設定ファイル（`system.env` / `setting.yaml` / `startup.sh`）の作成 | 必須。イメージには入っていません |
| 5〜6 | アプリケーションの起動と動作確認 | 必須 |
| 7 | Nginx リバースプロキシ | HTTPS・独自ドメインで公開するとき |
| 8 | 閉域ネットワーク（Azure）への構築 | インターネットに出られない環境 |

起動すると、WebUI（Streamlit）がポート 8501、API（FastAPI）がポート 8899 で待ち受けます。エージェント・RAG・マスタなどの中身は、次章「セットアップガイド」で設定します。

### 前提条件

- Docker がインストール済みであること
- いずれかのLLM APIキーを取得済みであること（OpenAI / Google Gemini / Anthropic Claude / Grok）。同梱のサンプルエージェントでのチャットも含め、回答の生成には必ずキーが要ります。API の利用料（トークン課金）は、RAG の展開とチャットのたびにかかります（「はじめに」を参照）
- 知識のベクトル検索（RAG）・会話メモリの類似度・分析で使う埋め込みは、OpenAI の埋め込みモデル（`system.env` の `EMBEDDING_MODEL`、既定 `text-embedding-3-large`）で作ります。OpenAI 以外の LLM を使う場合も、埋め込み用に OpenAI か Azure OpenAI（`EMBED_PROVIDER="azure"`）のキーを用意します

次のものは、使う機能に応じて用意します（無くても起動します）。

- Web 検索の API キー — 回答に Web の情報を足す場合（「Web検索の設定」を参照）
- PostgreSQL — 会話履歴やマスタをデータベースに置く場合、分析ミラーを使う場合（[docs/SETUP_POSTGRESQL.md](docs/SETUP_POSTGRESQL.md)）
- Notion のトークン — Notion を RAG の取り込み元やフィードバックの保存先にする場合
- ポート 8501（WebUI）と 8899（API）が空いていること。変えるときは「3. コンテナの起動」の `-p` で変えます

### 1. リポジトリの取得

```bash
git clone https://github.com/m07takash/DigitalMATSUMOTO.git
cd DigitalMATSUMOTO
```

### 2. Dockerイメージのビルド

```bash
docker build -t digimatsumoto .
```

ビルドでは以下が自動的にインストールされます：
- Python3 および `requirements.txt` に記載の全パッケージ
- MeCab（日本語形態素解析）+ NEologd辞書
- 日本語フォント（IPAex, Noto CJK）

### 3. コンテナの起動

**コンテナは待機状態で起動します。サービスは自動起動しません。**

```bash
docker run -d --name digimatsumoto \
  -p 8501:8501 \
  -p 8899:8899 \
  digimatsumoto
```

| ポート | 用途 |
|-------|------|
| 8501 | Streamlit WebUI |
| 8899 | FastAPI エンドポイント |
| 8891 / 8895 | 予備（`Dockerfile` で EXPOSE 済み。標準の `startup.sh` では未使用） |

※ポート番号は必要に応じて変更してください。

イメージには **`system.env` / `setting.yaml` / `startup.sh` が含まれていません**（`.dockerignore` で除外。APIキーや環境依存のパスを焼き込まないため）。含まれるのは `*_sample` の雛形だけです。そのためコンテナは起動直後、何をすべきかを表示して待機します。

```bash
docker logs digimatsumoto
```

```
==================================================================
 DigitalMATSUMOTO container is up. No service has been started.
==================================================================

Configuration files:
  [MISSING] system.env        <- cp system.env_sample system.env
  [MISSING] setting.yaml      <- cp setting.yaml_sample setting.yaml
  [MISSING] startup.sh        <- cp startup.sh_sample startup.sh
```

`[MISSING]` が消えるまで次のステップを進めます。**この時点で `http://localhost:8501` にアクセスしても繋がりません**（まだ何も起動していないため）。故障ではありません。

> **ホスト側でファイルを編集したい場合**は、ボリュームマウントを付けます。設定ファイルをホスト側に置けるので、`docker rm` してもコンテナ外に残ります。
>
> ```bash
> docker run -d --name digimatsumoto \
>   -p 8501:8501 -p 8899:8899 \
>   -v $(pwd):/app/DigitalMATSUMOTO \
>   digimatsumoto
> ```
>
> マウントしない場合、次のステップで作る設定ファイルはコンテナ内にのみ存在し、**`docker rm` で消えます**。

### 4. 設定ファイルの作成（system.env / setting.yaml）

コンテナに入り、雛形から 3 つの設定ファイルを作ります。いずれも `.gitignore` / `.dockerignore` の対象なので、**リポジトリにもイメージにも存在しません。必ず自分で作成します。**

```bash
docker exec -it digimatsumoto bash

cp system.env_sample   system.env     # APIキー・DB接続など（要編集／エディタは vim 同梱）
cp setting.yaml_sample setting.yaml   # フォルダ構成・既定値（通常はそのままで可）
cp startup.sh_sample   startup.sh     # 起動スクリプト（実行権限付きでコピーされます）
```

`setting.yaml` はフォルダパス等をアプリ起動時に読み込むため、**無いと起動時点で落ちます**。編集不要でもコピーは必須です。

続いて `system.env` を編集します。

**必須設定：**

| 変数 | 説明 |
|------|------|
| `OPENAI_API_KEY` | OpenAI APIキー（GPTおよびEmbeddingモデルで使用） |

> 使用するLLMに応じて `GEMINI_API_KEY`、`ANTHROPIC_API_KEY`、`XAI_API_KEY` も設定してください。

**基本設定：**

| 変数 | デフォルト | 説明 |
|------|-----------|------|
| `TIMEZONE` | `Asia/Tokyo` | タイムゾーン |
| `LOGIN_ENABLE_FLG` | `N` | ログイン認証の有効化（`Y` で有効） |
| `LOGIN_AUTH_METHOD` | `JSON` | ログイン認証方法（旧方式）。`JSON`: `USER_MST_FILE`を使用 / `RDB`: PostgreSQLの`digim_users`テーブルを使用（初回アクセス時に自動作成）。`setting.yaml` の `MST_STORE_METHOD=PostgreSQL` が設定されていればそちらが優先され、この値は無視される |
| `DEFAULT_GROUP` | `User` | 全員の土台にするロール（[ロールマスター](#ロールマスター)）のグループ名。ロールの無いグループの人もこのロールになる |
| `HISTORY_ARCHIVE_API_TOKEN` | （未設定） | API の `/admin/history/*`（履歴の退避・削除・復元）を有効にするトークン。未設定ならそれらは 403。WebUI / CLI / スケジューラには関係しない |
| `COOKIE_SECRET` | （未設定） | ログイン状態を保つ Cookie の署名鍵。**必ず自分の長いランダム値を設定してください** — 未設定だとソースコードに書かれた共通の値で署名され、それを知っていれば誰でも任意のユーザーの Cookie を作れます。変えると全員がログアウトします |
| `AGENT_PERSONA_SOURCE` | `EXCEL` | エージェントペルソナのソース。`EXCEL`: `user/common/agent/persona_data/`配下のxlsx / `RDB`: `digim_agent_personas`テーブル / `NOTION`: エージェントの `PERSONA_NOTION_DBS` で指定した Notion DB / `BOTH`: Excel と RDB をマージ。`NOTION,EXCEL` のようにカンマ区切りで並べると、その順にマージ（同じ persona_id は先の方を使う） |
| `USER_MEMORY_HISTORY_BACKEND` / `NOWADAY_BACKEND` / `PERSONA_BACKEND` | `EXCEL` | ユーザーメモリ各層の保存先（EXCEL/NOTION/RDB）。詳細は「ユーザーメモリ（階層的ユーザー理解）」を参照 |
| `USER_MEMORY_DEFAULT_LAYERS` | `persona,nowaday,history` | ユーザーメモリのシステムデフォルト有効層（空文字 `""` で全Off） |
| `USER_MEMORY_AUTO_APPROVE_THRESHOLD` | `0.8` | Persona項目をconfidenceで自動承認する閾値 |
| `USER_MEMORY_PERSONA_MAX_CHARS_PER_FIELD` | `300` | Persona各フィールドの保持文字数上限 |
| `USER_MEMORY_HISTORY_MAX_CHARS` | `800` | Historyメモリ注入の合計文字数上限 |
| `EMBEDDING_MODEL` | `text-embedding-3-large` | 埋め込みベクトルモデル（tiktokenトークナイザ選択にも使用） |
| `EMBED_PROVIDER` | `openai` | 埋め込み生成プロバイダ。`openai` または `azure`。`azure` の場合は `AZURE_OPENAI_*` と `AZURE_OPENAI_EMBED_MODEL` を併用 |
| `TRANSCRIBE_PROVIDER` | `openai` | 音声→テキスト（Whisper）のプロバイダ。`openai` または `azure`。`azure` の場合は `AZURE_OPENAI_WHISPER_MODEL` を併用 |
| `WEB_TITLE` | `Digital Twin` | WebUIのタイトル |
| `WEB_DEFAULT_AGENT_FILE` | `agent_10Sample.json` | WebUIのデフォルトエージェント |
| `WEB_MAX_UPLOAD_SIZE` | `500` | ファイルアップロード上限（MB） |

**マスターファイル設定：**

| 変数 | デフォルト | 説明 |
|------|-----------|------|
| `USER_MST_FILE` | `sample_users.json` | ユーザーマスター |
| `RAG_MST_FILE` | `sample_rags.json` | RAGマスター |
| `PROMPT_TEMPLATE_MST_FILE` | `sample_prompt_templates.json` | プロンプトテンプレート |

**オプション設定（PostgreSQL）：**

分析用DBを使用する場合は以下を設定します（詳細は `docs/SETUP_POSTGRESQL.md` / `docs/SETUP_POSTGRESQL_AZURE.md` を参照）。

| 変数 | 説明 |
|------|------|
| `POSTGRES_HOST` | ホスト名 |
| `POSTGRES_PORT` | ポート番号 |
| `POSTGRES_DB` | データベース名 |
| `POSTGRES_USER` | ユーザーID |
| `POSTGRES_PASSWORD` | パスワード |

**オプション設定（Notion連携）：**

フィードバックやRAGデータの保存先としてNotionを使用する場合に設定します。

| 変数 | 説明 |
|------|------|
| `NOTION_VERSION` | Notion APIバージョン（`2022-06-28`） |
| `NOTION_TOKEN` | Notionインテグレーショントークン |
| `NOTION_MST_FILE` | NotionDB定義ファイル（`sample_notion_db.json`） |

**オプション設定（Azure OpenAI Service）：**

Azure 上の gpt-* / dall-e / gpt-image-* 等のデプロイをチャット・画像生成エンジンとして使う場合、および埋め込み・音声書き起こしを Azure 経由で行う場合に設定します。

| 変数 | 説明 |
|------|------|
| `AZURE_OPENAI_ENDPOINT` | Azure OpenAI リソースのエンドポイントURL |
| `AZURE_OPENAI_API_KEY` | APIキー |
| `AZURE_OPENAI_API_VERSION` | チャット/画像エンジン用APIバージョン（既定 `2024-12-01-preview`／gpt-5系で必要）。エージェント単位の上書きは `PARAMETER.api_version` |
| `AZURE_OPENAI_EMBED_MODEL` | 埋め込み用デプロイ名（`EMBED_PROVIDER="azure"` 時に使用） |
| `AZURE_OPENAI_WHISPER_MODEL` | Whisperデプロイ名（`TRANSCRIBE_PROVIDER="azure"` 時に使用） |

エージェントJSONの `ENGINE.LLM` で `FUNC_NAME: "generate_response_T_azure_openai"`、`ENGINE.IMAGEGEN` で `"generate_image_azure_dalle"` を指定。`MODEL` には**Azure上のデプロイ名**を入れます。`gpt-5*` / `o1` / `o3` / `o4` 系では `max_tokens` → `max_completion_tokens` に自動変換されます。

**OpenAI / Azure の組み合わせ例：**

| 運用形態 | env設定 |
|---|---|
| OpenAI のみ（従来） | 何も変更不要（`EMBED_PROVIDER` / `TRANSCRIBE_PROVIDER` は省略可、`OPENAI_API_KEY` のみ必要） |
| Azure で完結 | `EMBED_PROVIDER="azure"` / `TRANSCRIBE_PROVIDER="azure"` ＋ `AZURE_OPENAI_*` 一式。エージェントJSONは `generate_response_T_azure_openai`系を選択。OpenAI WebSearchツールは Azure等価機能なしのため未使用想定 |
| 混在 | サブシステムごとに `EMBED_PROVIDER` / `TRANSCRIBE_PROVIDER` を独立切替可（例: チャット=OpenAI、埋め込みのみAzure） |

### 5. アプリケーションの起動（コンテナ内で実行）

設定ファイルが揃ったら、**`./startup.sh` が標準の起動方法**です。WebUI（Streamlit）と FastAPI をまとめて起動します。

```bash
docker exec -it digimatsumoto ./startup.sh
```

`system.env` か `setting.yaml` が無い状態で実行すると、アプリ内部で落ちる前に理由を表示して停止します。

```
[startup.sh] system.env is missing. Copy system.env_sample to system.env and edit it first.
```

**バックグラウンドで起動したい場合**（`docker exec -it` は接続を切ると Streamlit も止まります）:

```bash
docker exec -d digimatsumoto ./startup.sh
```

FastAPI のログは コンテナ内 `/var/log/digim_api.log` に出ます。

**WebUI だけを起動したい場合**（デバッグ用）:

```bash
docker exec -it digimatsumoto bash
streamlit run WebDigiMatsuAgent.py --server.port 8501 --server.address 0.0.0.0
```

> `--server.address 0.0.0.0` を付けないとコンテナ外（ホストのブラウザ）からアクセスできない場合があります。

**停止するには** — フォアグラウンドの Streamlit は `Ctrl-C`、バックグラウンド起動時は次のとおりです。

```bash
docker exec digimatsumoto pkill -f "streamlit run"
docker exec digimatsumoto pkill -f gunicorn
```

> **`docker restart` / ホスト再起動の後はサービスが自動復帰しません。** コンテナは再び待機状態で上がるので、`./startup.sh` を実行し直してください（サービスは PID 1 ではなくなりました）。
>
> 本番運用などで自動復帰させたい場合は、設定ファイルをマウントした上で自動起動を有効にします。**マウント元のファイルはホスト側に実体が必要です**（存在しないパスを指定すると Docker が空のディレクトリを作ってしまい起動に失敗します）。コンテナ内で作成済みなら、先に取り出してください。
>
> ```bash
> # コンテナ内で作った設定をホストへ取り出す
> for f in system.env setting.yaml startup.sh; do
>   docker cp digimatsumoto:/app/DigitalMATSUMOTO/$f ./$f
> done
>
> docker rm -f digimatsumoto
> docker run -d --name digimatsumoto \\
>   -p 8501:8501 -p 8899:8899 \\
>   -v $(pwd)/system.env:/app/DigitalMATSUMOTO/system.env \\
>   -v $(pwd)/setting.yaml:/app/DigitalMATSUMOTO/setting.yaml \\
>   -v $(pwd)/startup.sh:/app/DigitalMATSUMOTO/startup.sh \\
>   -v $(pwd)/user:/app/DigitalMATSUMOTO/user \\
>   -e DIGIM_AUTOSTART=true \\
>   --restart unless-stopped \\
>   digimatsumoto
> ```
>
> `user/` もマウントしています。`.dockerignore` により `user/session*/` はイメージに含まれないため、マウントしないと**セッションや分析結果がコンテナ削除で消えます**。
>
> `DIGIM_AUTOSTART=true` のときだけ `entrypoint.sh` が `./startup.sh` を実行します。**既定は `false`（起動しない）** です。


### 6. 動作確認

`./startup.sh` を実行した状態で、ブラウザから `http://localhost:8501` にアクセスし WebUI が表示されれば完了です。

繋がらない場合は、まずコンテナの状態を確認します。

```bash
docker logs digimatsumoto          # 設定ファイルのチェックリスト
docker exec digimatsumoto ps aux | grep -E "streamlit|gunicorn"
```

| 症状 | 原因 |
|---|---|
| `docker logs` に `[MISSING]` が残っている | 設定ファイル未作成。手順 4 に戻る |
| `[ok]` が並ぶが 8501 に繋がらない | `./startup.sh` を実行していない（コンテナ起動だけではサービスは上がりません） |
| `docker restart` 後に繋がらなくなった | 仕様。再度 `./startup.sh` が必要 |

### 7. Nginx リバースプロキシの設定（本番環境向け）

HTTPS対応やドメイン運用を行う場合、Nginxをリバースプロキシとして配置します。以下はAzure VM + Let's Encrypt での構成例です。

#### グローバル設定（`/etc/nginx/nginx.conf`）

`http` ブロック内に以下を追加します。ファイルアップロード（PPTX/PDF等）でエラー（413）が出る場合はこの設定が必要です。

```nginx
http {
    client_max_body_size 500m;  # デフォルト: 1m
    ...
}
```

#### サイト設定（`/etc/nginx/sites-available/your-site`）

```nginx
# HTTP → HTTPS リダイレクト
server {
    listen 80;
    server_name your-domain.example.com;

    # Let's Encrypt 証明書更新用
    location /.well-known/acme-challenge/ {
        root /var/www/html;
    }

    location / {
        return 301 https://$host$request_uri;
    }
}

# HTTPS メインサイト
server {
    listen 443 ssl;
    server_name your-domain.example.com;

    ssl_certificate     /etc/letsencrypt/live/your-domain.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.example.com/privkey.pem;

    # Streamlit WebUI
    location / {
        proxy_pass http://127.0.0.1:8501/;
        proxy_read_timeout 300s;
        proxy_send_timeout 300s;
        proxy_connect_timeout 10s;

        # WebSocket対応（Streamlit必須）
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    # FastAPI
    location /api/ {
        proxy_pass http://127.0.0.1:8899/;
        proxy_read_timeout 300s;
        proxy_send_timeout 300s;
        proxy_connect_timeout 10s;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

#### 有効化とリロード

```bash
# サイト設定を有効化
sudo ln -s /etc/nginx/sites-available/your-site /etc/nginx/sites-enabled/

# 構文チェック
sudo nginx -t

# リロード
sudo systemctl reload nginx
```

> **WebSocket対応について：** StreamlitはWebSocketで通信するため、`proxy_http_version 1.1` と `Upgrade` / `Connection` ヘッダーの設定が必須です。これがないとWebUIが正常に動作しません。

> **タイムアウトについて：** LLM実行は数十秒〜数分かかることがあるため、`proxy_read_timeout` / `proxy_send_timeout` を十分な値（300s以上）に設定してください。

### 8. 閉域ネットワーク（Azure）への構築

pip / Git / apt が使えない閉域ネットワーク下の Azure 環境へ構築する場合は、ネット接続環境でビルド済みの Docker イメージを丸ごと持ち込む方式をとります。tar 化・分割転送・ロードから、Azure OpenAI への切り替え（エージェント定義の `FUNC_NAME` 変更）までの一連の手順は [docs/SETUP_OFFLINE_DOCKER.md](docs/SETUP_OFFLINE_DOCKER.md) を参照してください。

#### Azure / AWS へのワンタッチ切り替え（`scripts/switch_cloud.py`）

エージェントのエンジン・埋め込み・文字起こし・Web 検索を、Azure か AWS にまとめて切り替えます。何もつけずに実行すると**計画を出すだけ**で、`--apply` をつけたときだけ書き込みます（書き込む前に、元に戻せるスナップショットを取ります）。

```bash
python3 scripts/switch_cloud.py azure            # 計画だけ（何も書かない）
python3 scripts/switch_cloud.py azure --apply    # 切り替える
python3 scripts/switch_cloud.py aws --apply
python3 scripts/switch_cloud.py restore user/common/agent/_backup/cloud_switch_azure_<日時> --apply
python3 scripts/switch_cloud.py status           # 各エージェントが今どこで動くか
```

| 対象 | Azure | AWS |
|---|---|---|
| 全エージェントの `ENGINE.LLM` | Azure OpenAI（Azure AI Foundry）のエンジンを `ACTIVE`・`DEFAULT` にし、ほかは `ACTIVE: false`。無いエージェントには GPT エンジンの写しを `<名前>-Azure` で足す（`MODEL` はデプロイ名） | Bedrock のエンジンを同様に。無ければ `<名前>-Bedrock`（`MODEL` は推論プロファイル `us.openai.<モデル>`） |
| `ENGINE.IMAGEGEN` | `generate_image_azure_dalle` に同様に切り替え | Bedrock の画像生成が無いのでそのまま（一覧に出す） |
| 埋め込み・文字起こし（`system.env`） | `EMBED_PROVIDER` / `TRANSCRIBE_PROVIDER` を `azure` に | 対応が無いのでそのまま（一覧に出す） |
| Web 検索（`setting.yaml`） | `WEB_SEARCH_DEFAULT` を `AzureOpenAI` にし、`WEB_SEARCH_ENGINES_AVAILABLE` のほかは行頭 `#` で外す | `Bedrock` に同様 |

最後に、**デプロイが必要なモデルと、それを使うエージェント**（既定で使う / 選べる）・Web 検索・埋め込み・文字起こしのモデル、`system.env` に要るキー（値は出さず、設定済みかだけ）、閉域に移せないもの（読み上げ、AWS の画像・埋め込み・文字起こし）、外す必要のあるペルソナの `Engine` 設定を一覧で出します。スナップショットの中にも `report.md` として残ります。

- 切り替えた後は WebUI / API / スケジューラを再起動する（`system.env` と `setting.yaml` は起動時に読む）
- ペルソナの `Engine` は、エージェントで有効（`ACTIVE`）なエンジンだけが使える。切り替えで無効になったエンジンを指していると、ターンの最初にエラーになる（閉域の外へ呼び出さないため）。一覧に出たものは Notion などで空か `USER` にする
- 埋め込みは、RAG を作ったときと同じモデルを Azure にデプロイする（違うモデルにするとベクトルが合わず、全 RAG の作り直しになる）
- スナップショットには `system.env` の写しも入る（API キーを含むので権限 600 で置く）。不要になったら消す

---

## セットアップガイド

前章で起動した環境に、エージェントとその知識を設定していきます。同梱のサンプル（`sample_*.json`、`agent_10Sample.json` など）のままでも動くので、まず動かしてから必要な節を読んで変えていくのが近道です。ただし、サンプルも実際に LLM の API を呼ぶので API キーが必要で、チャットと RAG の展開で API の利用料がかかります。節は、エージェントを動かすのに要るもの（マスタ・履歴の保存先・知識・エージェント本体・処理の流れ）、回答を補う機能、運用の順に並んでいます。

| 節 | 何を決めるか |
|---|---|
| マスターデータの設定 | ログインユーザーと権限、RAG の一覧、プロンプトテンプレートなど `user/common/mst/` のマスタ。JSON か PostgreSQL に置きます |
| 会話履歴の保存バックエンド | 会話履歴の保存先（JSON / PostgreSQL / CosmosDB）と、分析ミラー・履歴の退避 |
| RAGデータの設定 | エージェントに持たせる知識（Vector / Graph / PageIndex）の準備と取り込み |
| エージェントの設定 | 人格・使う LLM・知識・Habit・SKILL などを1つの JSON に書く |
| プラクティスの設定 | 1ターンの中で LLM やツールをどの順に呼ぶか（チェーン） |
| Web検索の設定 | 回答に Web の情報を足すときの検索エンジンと、注入のしかた |
| ツールプラグインシステム | LLM 以外の動作（SKILL / Tool / スラッシュコマンド）の追加 |
| 引用付与 | 回答の文末に参照元の `[N]` と References を付ける追加の処理 |
| URL自動取得 | 入力に含まれる URL の本文を取得して添付ファイルにする |
| ユーザーメモリ | 対話相手の特徴・関心・価値観をセッションを越えて覚える |
| バックグラウンドジョブの管理 | RAG 更新やダイジェスト生成など、実行中のジョブの確認と停止 |
| 起動方法 | WebUI・API・ベンチマークの起動コマンド |

### マスターデータの設定

マスターデータは `user/common/mst/` 配下に配置します。`sample_` 付きのファイルがサンプルとして同梱されており、そのままでも動作しますが、通常は以下のようにコピーしてカスタマイズします。

| サンプルファイル | 運用ファイル | 用途 |
|----------------|------------|------|
| `sample_users.json` | `users.json` | ユーザーマスター |
| `sample_roles.json` | `roles.json` | ロールマスター（グループごとのメニュー・初期値・最初のエージェント） |
| `sample_rags.json` | `rags.json` | RAGマスター |
| `sample_prompt_templates.json` | `prompt_templates.json` | プロンプトテンプレート |
| `sample_category_map.json` | `category_map.json` | カテゴリ定義 |
| `sample_notion_db.json` | `notion_db.json` | Notion DB定義 |
| `sample_scheduled_jobs.json` | `scheduled_jobs.json` | スケジュールされたジョブ（Scheduler 画面で作成） |
| `sample_session_summary_presets.json` | `session_summary_presets.json` | セッションサマリーのテンプレート |
| `sample_messages.json` | `messages.json` | ターン実行中の進行メッセージ（サービスごとの文面、SKILL の表示名） |
| `sample_services.json` | `services.json` | サービス（`SERVICE_ID`）ごとの設定。スケジュールジョブがフロントエンドへ送るときの送り先・1回の件数・間隔 |
| `sample_web_search_guard.json` | `web_search_guard.json` | Web 検索のガードレール設定 |

運用ファイルが無いマスタは、同名の `sample_` ファイルを読みます（最初に画面から保存したときに運用ファイルが作られます）。

運用ファイルに切り替えるには `system.env` のマスターファイル設定を変更してください。

```env
USER_MST_FILE=users.json
RAG_MST_FILE=rags.json
PROMPT_TEMPLATE_MST_FILE=prompt_templates.json
```

#### WebUI での編集（Master Maintenance）

`Allowed["Master Maintenance"]` が `true` のユーザーには、画面上部の切り替えに **Master Maintenance** が出ます（既定 `false`）。10のマスタを、`MST_STORE_METHOD` に応じて JSON ファイルか `digim_mst` の行のどちらでも同じ画面で編集できます（users は `LOGIN_AUTH_METHOD=RDB` の `digim_users` にも対応）。

- **Entry** で1件ずつ（プロンプトテンプレートは `PROMPT_TEMPLATE` / `SPEAKING_STYLE` の下の1件ずつ、テンプレートの本文はテキストのまま）、**Whole document** でマスタ全体を JSON で編集します。新しいエントリの追加と削除もできます。
- 保存の前に形を検査します（例: テンプレートを `PROMPT_TEMPLATE` の外に置く、`job_id` の重複、`services` の `PUSH` にトークンを直接書く、はエラー）。
- **開いた後にマスタが変わっていたら保存しません**（別のユーザー、スケジューラの `last_run` の書き込み、別のタブ）。**Reload** で読み直してから編集し直します。
- 保存の前に、それまでの版を `user/common/mst/_backup/<マスタ名>/` に書きます（どちらの保存先でも、各マスタ最新30件）。**Backups** から選んで戻せます。
- users の `PW` は `********` で表示します。そのままなら今のパスワード、書き換えればその値を bcrypt でハッシュにして保存します。
- 反映のタイミングはマスタごとに画面に出ます（users は次のログイン、rags は Update RAG、scheduled_jobs は Reload Schedulers など）。PostgreSQL モードでは、ほかのプロセスへの反映は最大 `MST_STORE_CACHE_SEC` 遅れます。

#### 進行メッセージ（`messages` マスタ）

ターンの実行中に出る1行（WebUI の「⏳ …」、API の `progress.message`）は `user/common/mst/messages.json`（サンプルは `sample_messages.json`）の文面で表示します。マスタに無いものは従来の英語のままです。Master Maintenance の **Progress messages** から編集できます。

```json
{
    "STATUS": {
        "llm_running": {"DEFAULT": "回答を考えています…", "LINE": "ちょっと考え中です"},
        "chain_running": {"DEFAULT": "{index}/{count} 番目のエージェントが実行中（{type}）"}
    },
    "SKILL": {
        "refine_expression": {"AFTER": "表現を整えています", "LINE": {"AFTER": "言い回しを直しています"}},
        "WebSearch": {"DEFAULT": "Web を検索しています"}
    }
}
```

- `STATUS` はステップごと（`web_search_start` / `rag_query_gene_start` / `rag_start` / `llm_running` / `citations_inserting` / `digest_generating` / `thinking` / `thinking_turn` / `thinking_preview` / `thinking_turn_preview` / `personas_selecting` / `skill_before` / `skill_after` / `chain_running` / `batch_qa` / `running`）。`DEFAULT` が基本の文面で、`SERVICE_ID`（`Streamlit` / `LINE` など、呼び出し元のサービス）ごとに上書きできます。
- `{turn}` `{max_turns}` `{max}` `{name}` `{index}` `{count}` `{type}` `{sheet}` などはステップの値で埋まります（使える値は保存時の検査が教えます。埋まらない `{…}` はそのまま表示）。
- `SKILL` は SKILL ごとの表示名です（`BEFORE` / `AFTER` / 両方に使う `DEFAULT`、サービスごとの上書きも可）。無い SKILL は「SKILL[AFTER]:refine_expression」のような従来の表示です。表現を書き換える SKILL が複数同時に走るときは「 / 」でつないで1行にします。
- API の `progress` には、文面と一緒に `message_code` / `message_params` も返るので、フロントエンドが自分の言葉に置き換えることもできます。

#### マスタデータの保存バックエンド

`user/common/mst/` 配下の10マスタ（`users` / `roles` / `rags` / `prompt_templates` / `notion_db` / `category_map` / `scheduled_jobs` / `session_summary_presets` / `services` / `messages`）は、`setting.yaml` の **`MST_STORE_METHOD`** で**まとめて**保存先を切り替えられます。既定は **JSON**（従来通りファイル）。

| モード | 保存先 | 特徴 |
|---|---|---|
| **JSON**（既定） | `user/common/mst/*.json` | 追加依存なし。手で編集でき、git で差分が追える |
| **PostgreSQL** | `digim_mst` テーブル（1マスタ 1 行・JSONB） | 複数インスタンスで同じマスタを共有できる。読み取りは `MST_STORE_CACHE_SEC`（既定 10 秒）でプロセス内キャッシュ |

- 切り替えても自動では移行されません。`python3 DigiM_MstStore.py import` で JSON → DB に一度だけ取り込み、`export` で DB → JSON に書き戻せます（`list` で行／ファイルの有無を確認）。
- DB に接続できないときは、その呼び出しだけ JSON ファイルを読んでエラーログを出します（アプリは起動できる）。
- `LOGIN_AUTH_METHOD=RDB`（`digim_users`）は旧方式で、`MST_STORE_METHOD` が `JSON` のときだけ効きます。`PostgreSQL` なら users も `digim_mst` に入り、旧フラグは警告つきで無視されます。
- コードから読むときは `DigiM_MstStore.load("<論理名>")` を使います（ファイルパスを直接開かない）。

### 会話履歴の保存バックエンド

`setting.yaml` の `SESSION_STORE_METHOD` で選択します。デフォルトは **JSON**（従来通り 1 セッション 1 ファイル）。数百ターン規模のセッションを扱う場合や複数プロセスから同時に書き込む場合は PostgreSQL / CosmosDB を推奨。

| モード | 保存先 | 特徴 |
|---|---|---|
| **JSON**（既定） | `user/<prefix><session_id>/chat_memory.json` を丸ごと read/write | 追加依存なし。小規模セッション向き。大規模化するとファイル全読み・全書きで遅くなる |
| **PostgreSQL** | `digim_chat_history` テーブル（JSONB payload / turn 1 行）| turn 単位の UPSERT なので長期セッションでも速い。`digim_dialogs` (analytics ミラー) とは別テーブル |
| **CosmosDB** | Cosmos SQL API コンテナ（partition_key=`/session_id`, doc 1 = 1 turn）| Azure 環境向け。企業チャットボット構成の定番 |

**共通ルール**：
- `SESSION_STORE_METHOD` を切り替えても、**既にディスクに存在する `chat_memory.json` は引き続き JSON 経路で R/W されます**（既存セッションは壊れない）
- 新規セッションのみ選択したバックエンドに書かれます
- サイドファイル（`status.yaml` / `vec/*.npy` / `contents/` / `analytics/`）は選択に関わらずディスク側で維持されます
- **PostgreSQL / CosmosDB に繋がらないとき**は、`SESSION_STORE_FALLBACK`（`setting.yaml`）で決まります。既定の `"none"` は読み書きをエラーにしてターンを失敗させます。`"file"` はそのときだけローカルの `chat_memory.json` を使いますが、DB にあるセッションは空の履歴として読まれ、書いたファイルが以後優先されるため、DB が戻ってもそのセッションは障害中のターンだけに見えます（書いたセッション ID はエラーログに出ます）

#### PostgreSQL バックエンドのセットアップ

**1. `system.env` に接続情報を追加**

```env
POSTGRES_HOST=your-host.example.com
POSTGRES_PORT=5432
POSTGRES_DB=digimatsu
POSTGRES_USER=digim_app
POSTGRES_PASSWORD=***
# オプション: SSL 制御。デフォルト require、Azure Postgres なら必須
POSTGRES_SSLMODE=require   # or "prefer" / "disable"
```

**2. `setting.yaml` を PostgreSQL モードに**

```yaml
SESSION_STORE_METHOD: "PostgreSQL"
```

**3. テーブルを作成**（初回書き込み時に自動作成されますが、DBA が事前に流したい場合は以下 DDL）

```sql
-- Runtime chat-history storage. Row per (seq, sub_seq); payload in JSONB.
-- sub_seq = 0 は SETTING 行、sub_seq >= 1 は対話ターン。
CREATE TABLE IF NOT EXISTS digim_chat_history (
    session_id  TEXT      NOT NULL,
    seq         INTEGER   NOT NULL,
    sub_seq     INTEGER   NOT NULL,
    data        JSONB     NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (session_id, seq, sub_seq)
);
CREATE INDEX IF NOT EXISTS idx_digim_chat_history_session
    ON digim_chat_history (session_id);
CREATE INDEX IF NOT EXISTS idx_digim_chat_history_session_seq
    ON digim_chat_history (session_id, seq DESC);

-- Master data (users / rags / prompt_templates / notion_db / category_map /
-- scheduled_jobs / session_summary_presets / services / messages) when MST_STORE_METHOD=PostgreSQL.
-- One row per master; the payload is the whole JSON document.
CREATE TABLE IF NOT EXISTS digim_mst (
    name        TEXT PRIMARY KEY,
    data        JSONB NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- History retention (DigiM_HistoryArchive). Same shape as digim_chat_history,
-- plus when the copy was taken; updated_at is the live row's own timestamp.
CREATE TABLE IF NOT EXISTS digim_chat_history_archive (
    session_id  TEXT        NOT NULL,
    seq         INTEGER     NOT NULL,
    sub_seq     INTEGER     NOT NULL,
    data        JSONB       NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL,
    archived_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    -- Set when the turn was pruned out of live (kept here; restorable).
    pruned_at   TIMESTAMPTZ,
    pruned_zip  TEXT,
    PRIMARY KEY (session_id, seq, sub_seq)
);
-- One row per backed-up session: what was copied, and whether it was purged.
CREATE TABLE IF NOT EXISTS digim_chat_history_archive_sessions (
    session_id   TEXT PRIMARY KEY,
    rows         INTEGER     NOT NULL,
    content_md5  TEXT        NOT NULL,
    backed_up_at TIMESTAMPTZ NOT NULL,
    purged_at    TIMESTAMPTZ,
    zip_name     TEXT,
    restored_at  TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_digim_chat_history_archive_sessions_purged
    ON digim_chat_history_archive_sessions (purged_at);
```

既存テーブル（`digim_sessions` / `digim_dialogs` / `digim_references` / `digim_user_memory_*`）に貼るインデックスの一覧は [docs/SETUP_POSTGRESQL.md](docs/SETUP_POSTGRESQL.md) の「インデックスの作成」にまとめてあります（すべて `IF NOT EXISTS` なので既存 DB に再実行して問題ありません）。分析ミラーの退避テーブル（`digim_sessions_archive` / `digim_dialogs_archive` / `digim_references_archive`）は列がミラーに追従するため DDL を載せていません。初回の backup で自動作成されます（キーと分析クエリの例は同じ docs の 4-10）。

**PostgreSQL に作られるテーブルの一覧**（手順は [docs/SETUP_POSTGRESQL.md](docs/SETUP_POSTGRESQL.md)。Azure は [docs/SETUP_POSTGRESQL_AZURE.md](docs/SETUP_POSTGRESQL_AZURE.md)）

| テーブル | 用途 | 作成 | 手順書の節（Azure 版は 4- を 6- に） |
|---|---|---|---|
| `digim_sessions` / `digim_dialogs` / `digim_references` | 分析ミラー（セッション・対話・参照） | **手順書の DDL を流す**（自動では作られません） | 4-1〜4-4 |
| `digim_steps` | ターンごとのサポートエージェント・Web 検索・SKILL・書き換え・ジョブ | 最初のエクスポートで自動 | 4-12 |
| `digim_chat_history` | 会話履歴のライブストア（`SESSION_STORE_METHOD=PostgreSQL`） | 最初の書き込みで自動 | 4-13 |
| `digim_chat_history_archive` / `_sessions` | 会話履歴の退避と台帳 | 最初の backup で自動 | 4-9 |
| `digim_sessions_archive` / `digim_dialogs_archive` / `digim_references_archive` / `digim_steps_archive` | 分析データの退避（削除しない。Performance Explorer が読む） | 最初の backup で自動（列はミラーに合わせる） | 4-10 |
| `digim_pe_scores` | Performance Explorer の達成度スコア | 最初の採点で自動 | 4-11 |
| `digim_mst` | マスタデータ（`MST_STORE_METHOD=PostgreSQL`） | 最初の読み書きで自動 | 4-8 |
| `digim_users` | ログイン認証（旧方式 `LOGIN_AUTH_METHOD=RDB`） | 最初のアクセスで自動 | 4-5 |
| `digim_agent_personas` | エージェントペルソナ（`AGENT_PERSONA_SOURCE=RDB`） | 最初のアクセスで自動 | 4-6 |
| `digim_user_memory_history` / `_nowaday` / `_persona` | 階層的ユーザーメモリ（`USER_MEMORY_*_BACKEND=RDB`） | 最初のアクセスで自動 | 4-7 |

手で作る必要があるのは分析ミラーの3表と `vector` 拡張だけです。分析ミラーが無いと、エクスポート・Performance Explorer・分析データの退避が動きません。

**役割分担**：`digim_chat_history` は Chat 実行中のライブ R/W 用、`digim_sessions` / `digim_dialogs` / `digim_references` は**分析用の正規化ミラー**です。両者は別テーブルで、前者は turn 全体を JSONB で持つため高速ですが `SELECT` での分析には向きません。分析クエリは必ず後者を見てください。

#### 会話ターンの自動エクスポート（`DB_EXPORT_AUTO`）

ターンが保存されるたびに、そのセッションの未エクスポート分（`seq > last_seq`）が**バックグラウンドで**正規化テーブルへ書き出されます。

```
digim_chat_history            ← 実行時。turn 単位 UPSERT（変更なし）
        │ ターン確定後、別スレッドで差分エクスポート
        ▼
digim_sessions / digim_dialogs / digim_references   ← 分析はこちらを SELECT
```

| 項目 | 内容 |
|---|---|
| 有効化 | `system.env` の `DB_EXPORT_AUTO`（既定 `Y`、`N` で無効）。`POSTGRES_*` 未設定なら自動的に無効 |
| 実行タイミング | ダイジェスト生成スレッドの完了を待ってから（`digest_text` を含めるため）。チャットの応答速度には影響しません |
| 差分管理 | `status.yaml` の `db_export: {status, last_seq}`。保存のたび `UNDO` になり、成功で `DONE` |
| 失敗時 | ロールバックして `UNDO` のまま。次ターンで同じ範囲を再試行し、チャットはエラーになりません |
| 冪等性 | 既に `DONE` かつ `last_seq >= 最新 seq` なら `skip` |
| ステップ | サポートエージェント（Thinking・RAG クエリ生成・メタ検索・ダイジェスト）、Web 検索、SKILL、回答の書き換え、ターンを起動したジョブを、1ステップ1行で `digim_steps` に書きます（エージェント・モデル・所要時間・トークン・状態）。表は最初のエクスポートで自動作成されます |
| ベクトル | ターンが実行時に保存した入力ベクトル（`vecs/<seq>-<sub>_queries.npy` の先頭行）と回答ベクトル（`_answer.npy`）を、`query_vec` / `response_vec` が空の行に取り込みます。埋め込み API は呼びません |
| 入力の文面 | `user_input` からは、BEFORE の SKILL が差し込んだブロックを取り除きます（以前に保存されたターンには Web 検索結果がそのまま入っているため） |
| 退避への反映 | エクスポートしたセッションを、続けて分析データの退避テーブル（`digim_*_archive`）へも写します。失敗してもエクスポートは成功のままで、次の backup が写します |
| 読み直し | ミラーにある最後のターンから読み直します。画像生成やチェーンの次のペルソナは、書き出しの後に同じターンへ保存されることがあるためです。既にある対話の行は参照ごと飛ばすので重複しません |

取りこぼしの回収はサイドバー Sessions → **Retry Pending Exports**（状態が DONE でないセッションだけを読む。自動エクスポートは次のターンが来たセッションしか再試行しないため、使われなくなったセッションはここで拾う）。埋め込み生成（`vectorize_dialogs`）は API 課金が発生するため**自動化していません**。**Vectorize Dialogs** ボタンで明示的に実行します。

差分エクスポートは追記だけなので、書き出したターンは書き出した時点の内容のままです（後から付けた削除フラグ・メモリ除外・ダイジェスト・回答の書き換えは反映されません）。履歴と揃えるときは `python3 DigiM_DB_Export.py resync` を使います（`--dry-run` で件数だけ確認、`--session <ID>` で個別指定、`--archive` で続けて分析データの退避テーブルへも写す）。対話の行は ID とベクトルを保ったまま更新し、ベクトルは元の本文が変わった行だけ空に戻して `vectorize_dialogs` の対象にします。参照は自分のターン（`session_id, seq, sub_seq`）の対話に `dialog_id` で紐付きます。履歴が残っていないセッションも含めて紐付けだけを直すのは `relink` です。

単一セッションだけ処理したい場合:

```python
import DigiM_DB_Export as dbex
dbex.export_session("20260907_012345_0")       # 例外を投げる
dbex.export_session_safe("20260907_012345_0")  # 例外を握って dict を返す（自動実行はこちら）
dbex.resync_session("20260907_012345_0", dry_run=True)  # 履歴との差分を数えるだけ（False で書き込む）
```

**依存パッケージ**：`psycopg2-binary`（`requirements.txt` に含まれています）

#### CosmosDB バックエンドのセットアップ

**1. `system.env` に接続情報を追加**

```env
COSMOS_ENDPOINT=https://your-account.documents.azure.com:443/
COSMOS_KEY=***
```

**2. `setting.yaml` を CosmosDB モードに**

```yaml
SESSION_STORE_METHOD: "CosmosDB"
COSMOS_DATABASE: "digimatsu"      # 既定
COSMOS_CONTAINER: "chat_history"  # 既定
```

**3. Cosmos DB 側で Database + Container を作成**（Azure Portal / az CLI いずれでも）

```bash
# Azure CLI 例
az cosmosdb sql database create \
    --account-name <your-cosmos-account> \
    --resource-group <your-rg> \
    --name digimatsu

az cosmosdb sql container create \
    --account-name <your-cosmos-account> \
    --resource-group <your-rg> \
    --database-name digimatsu \
    --name chat_history \
    --partition-key-path "/session_id" \
    --throughput 400
```

または Data Explorer の「New Container」から手動作成でも OK です。Partition key は `/session_id` を指定してください。

**依存パッケージ**：`azure-cosmos`（`requirements.txt` に収録済み）

現行の `requirements.txt` でビルドしたイメージには最初から含まれます。それ以前にビルドした既存コンテナでは以下を実行してください。

```bash
pip3 install -r requirements.txt
```

CosmosDB モードで起動しつつパッケージが未インストールの場合、自動で JSON にフォールバック（警告ログ）します。

#### モード切替時の運用

- **既存 JSON セッションの動作**：`chat_memory.json` がディスクに残っている限り、JSON 経路でそのまま読めます。上書きも JSON ファイルに戻ります。
- **既存セッションを PG/Cosmos に移行したい場合**：手動で JSON を読んで INSERT / upsert するスクリプトを用意する必要があります（今のところ自動移行 CLI は未提供）。
- **元に戻したい場合**：`SESSION_STORE_METHOD: "JSON"` に戻すだけ。既に PG/Cosmos に書かれた新規セッションはそちらに残り、JSON モードでは読めなくなるので注意（バッチで JSON にエクスポートし直す運用が必要）。

#### 会話履歴の退避と削除（History Retention）

古くなった会話履歴を退避してから削除します。削除の単位は**セッション丸ごと**（purge）か、セッションの中の**古いターン丸ごと**（prune）のどちらかです（チェーンの途中の回答だけを消すと、残った回答の入力が消えた回答を指したままになるため、ターンより細かくは消しません）。処理本体は `DigiM_HistoryArchive.py` で、WebUI・CLI・スケジューラ・API のどこから呼んでも同じ関数が動きます。

| 保存先 | backup（何度流してもよい・スケジュール向き） | purge（指定日数以上更新の無いセッション） |
|---|---|---|
| **JSON** | 対象セッションのフォルダを ZIP 化（削除はしない） | ZIP 化 → 検証 → フォルダ削除 |
| **PostgreSQL** | 変更のあったセッションの行を `digim_chat_history_archive` に複製 | 退避テーブルへ複製 → 照合 → ZIP 化 → ライブ行とフォルダを削除 |
| **CosmosDB** | 変更のあったドキュメントを退避コンテナ（`COSMOS_ARCHIVE_CONTAINER`、既定 `chat_history_archive`）に複製 | 同上（ドキュメント単位） |

- **保存先はセッションごとに判定**します。PostgreSQL/Cosmos モードでもフォルダに `chat_memory.json` がある旧セッションは JSON として扱います。
- **期限は「会話の最終ターン」と「履歴の最終書込」の新しい方から数えます**。前者は `status.yaml` の `last_update_date`、後者は PostgreSQL なら行の `updated_at`、JSON なら `chat_memory.json` の更新時刻です。スケジューラのジョブが既存セッションへ push で書き込んだ場合は `last_update_date` が動かないので、書込時刻も見ています。`status.yaml` 自体の更新時刻（エクスポート状態・ロック・非表示・名前変更でも変わる）は使いません。
- どの保存先でも**セッションフォルダ（`status.yaml` / `vecs` / `contents` / `analytics`）はディスクに残っている**ので、purge は履歴とフォルダの両方を消します（片方だけ消すと「一覧にあるのに空」か「誰も辿れない行」になる）。
- ZIP は `ARCHIVE_FOLDER` に1回の実行につき1つ（`sessions_archive_YYYYMMDD_HHMMSS.zip`）。中身は `session<ID>/…`（フォルダそのもの）＋ `session<ID>/chat_memory.json`（DB のセッションも書き出す）＋ `manifest.json`。**ZIP 単体で復元でき**、Performance Explorer の Agent セクションは従来どおり ZIP 内の `chat_memory.json` を分析に含めます。
- 削除の前に必ず：分析ミラー（`digim_dialogs` 等）を履歴全体と突き合わせて揃える（`resync_session`）→ 分析データの退避テーブルへ写す → 退避（PG は件数と内容ハッシュを照合）→ ZIP の CRC 検証。ZIP 作成後に履歴やフォルダが書き換わったセッションは削除せずスキップします。
- 対象外：`LOCKED`（実行中）のセッション、WebUI で開いているセッション、指定日数以内に更新されたセッション。DB に接続できないときは、フォルダしか見えないセッションを空と見なさず対象外にします。
- 分析ミラー（`digim_sessions` / `digim_dialogs` / `digim_references`）と `digim_user_memory_*` は purge では削除しません。
- **分析データの退避**：`POSTGRES_*` が設定されていれば保存方式に関係なく、backup と purge のたびに分析ミラーを `digim_sessions_archive` / `digim_dialogs_archive` / `digim_references_archive` / `digim_steps_archive` へ写します。このとき、各セッションのユーザーが属するグループも `digim_sessions_archive.user_groups` に記録します（最初の退避時に一度だけ書き、以後は変えません。ユーザーをマスタから消したり、別のグループへ移したりしても、過去のセッションのグループが残ります）。退避テーブルからは削除しないので、ミラーの古い行を消しても、ユーザー・エージェント・入力・出力・参照・ベクトル（`query_vec` / `response_vec`）を使った分析を続けられます。対話と参照は `(session_id, seq, sub_seq)` で結合します。ミラーを削るときはセッションかターンの単位で消してください（参照はターン内の順番 `ref_no` で持つため）。詳細は [docs/SETUP_POSTGRESQL.md](docs/SETUP_POSTGRESQL.md) の 4-10。
- 復元：フォルダは ZIP から、DB の行は退避テーブルから（無ければ ZIP の `chat_memory.json` から）戻します。まだ存在するセッションは上書き指定が無い限り拒否します。DB から退避したセッションを JSON モードで復元すると、ファイルのセッションとして戻ります。

**古いターンの削除（prune）**

使い続けているセッションでも、指定日数より前のターンだけを退避してから消します。条件は purge と同じ順番で確認します（分析ミラーを揃える → 分析データの退避テーブルへ写す → 退避して照合 → ZIP の CRC 検証 → 消す）。

- **ターン（seq）丸ごと**消します。SETTING 行も含みます。番号は振り直しません。新しいターンは最大の番号 + 1 になり、その最大の番号のターンは必ず残るので、番号が重なることはありません。
- **各セッションの最新 N ターンは日付に関係なく残します**（`ARCHIVE_KEEP_TURNS`、既定 10、最低 1）。最新の有効なターン（FLG=Y）も必ず残します。次のターンは最新のダイジェストを引き継ぐので、古い会話の要約は残ります。会話メモリで思い出せるのは残ったターンだけになります。
- ターンの日付は、そのターンのプロンプトと回答の時刻のうち新しい方です。日付の無いターンは消しません。
- フォルダからは、そのターンのファイル（`vecs/<seq>-<sub>_*.npy`、`analytics/<seq>-<sub>-*`、`contents/[IN]` / `[OUT]seq<seq>-<sub>_*`）だけを消します。`status.yaml` などセッション全体のファイルは残します。
- ZIP は purge と同じ置き場所・同じ形で、`chat_memory.json` には消したターンだけが入ります。`manifest.json` の各セッションに `"scope": "turns"` と `"seqs"` が付きます。この ZIP はセッションのバックアップとしては数えません（引数なしの restore はセッション全体の ZIP だけから選びます）。
- PostgreSQL / Cosmos では、退避テーブルの行に `pruned_at` / `pruned_zip` が付きます。以後の backup はこの行を消さず、照合にも含めません。セッションごと purge した後にそのセッションを復元すると、purge した時点の状態（prune 後）に戻ります。消したターンは、続けてそのターンの ZIP から戻します。
- 復元は、ターンの ZIP を選んで **Restore Session** を押すと、元のセッションにターンが戻ります（同じ番号のターンがあれば上書き指定が必要です）。セッションが無いときは、先にセッションを復元します。
- 分析ミラーと退避テーブルの行は消しません。Performance Explorer の Agent セクションは、ライブのセッションに無いターンを ZIP から読みます。
- 画面では、残っている最初のターンより前に「Turns 1-N of this session were moved to the history archive.」と表示します。

**呼び出し方**

| 経路 | 方法 |
|---|---|
| WebUI | サイドバー Sessions → **History Retention**（Session Archive 権限）。Idle Days → **Preview**（対象と容量）→ **Backup Now** → 確認チェック → **Purge Old Sessions**。古いターンは **Old Turns** の Turn Age Days / Keep Newest → **Preview Turns** → 確認チェック → **Prune Old Turns**。ZIP 選択 → **Prepare Download** / **List Sessions in ZIP** → **Restore Session** |
| CLI | `python3 DigiM_HistoryArchive.py list --days 90` / `backup [--days N] [--dry-run]` / `purge --days 90 [--dry-run]` / `prune [--days N] [--keep K] [--session ID] [--dry-run]` / `restore --session <ID> [--zip NAME] [--overwrite]` / `archives` |
| スケジューラ | ジョブのステップ種別 `history_archive`（`action`: `backup` / `purge` / `prune`、`days`、prune は `keep_turns` も）。例：退避を毎日（`backup`, `days=0`＝DB 複製のみ）、削除を月1（`purge`, `days=90`）、古いターンの削除を週1（`prune`, `days=30`, `keep_turns=10`） |
| API | `/admin/history/*`（下記 API リファレンス）。`system.env` の `HISTORY_ARCHIVE_API_TOKEN` を設定したときだけ有効 |

日数の既定値は `setting.yaml` の `ARCHIVE_DAYS`（prune は `ARCHIVE_TURN_DAYS`）、prune で残すターン数は `ARCHIVE_KEEP_TURNS`、ZIP の置き場所は `ARCHIVE_FOLDER` です。画面・CLI・スケジューラ・API で指定すると、そちらが優先されます。

> PostgreSQL / Cosmos の保存は**変更のあった行だけ**を書き込みます（以前は保存のたびにセッション全体を書き直しており、216 行 / 29.7 MB のセッションで 1 回 11.5 秒かかっていました）。

#### ユーザーマスター

```json
{
  "USER0001": {
    "Name": "表示名",
    "PW": "パスワード",
    "Group": ["User"],
    "Agent": "agent_10Sample.json",
    "Allowed": {
      "Session Archive": true,
      "RAG Management": true,
      "Exec Setting": true,
      "RAG Setting": true,
      "Feedback": true,
      "Details": true,
      "Analytics Knowledge": true,
      "Analytics Compare": true,
      "WEB Search": true,
      "Book": true,
      "Download Md": true,
      "Knowledge Explorer": true,
      "Scheduler": false,
      "Master Maintenance": false,
      "Agent Maintenance": false,
      "User Memory": true,
      "User Memory Layers": ["persona", "nowaday", "history"]
    },
    "Defaults": {
      "Streaming Mode": true,
      "Memory Use": true,
      "Language": "Japanese"
    }
  }
}
```

| 項目 | 説明 |
|------|------|
| `Name` | WebUIに表示されるユーザー名 |
| `PW` | パスワード（初回ログイン時にbcryptハッシュ値へ自動変換される） |
| `Group` | ユーザーグループ（配列。後述） |
| `Agent` | デフォルトで使用するエージェントファイル名 |
| `Allowed` | 各機能の表示/非表示を制御（`true`/`false`）。Admin グループは全部 `true` で、`false` と書いたものだけ外れる |
| `Defaults` | ログイン時にセッションへ適用される初期値（後述、任意） |

**Allowedの設定項目：**

| キー | 説明 |
|------|------|
| `Session Archive` | セッションアーカイブ機能 |
| `RAG Management` | RAGデータ管理（Update RAG Data等） |
| `Conversation Settings` | Chat 画面の「**Conversation Settings**」エクスパンダ全体（Streaming/Memory/Web検索/BOOK/Personality Override/User Memory/Session Summary/Time/Situation/Skills）の表示ゲート。既定 `true`。<br>※ 旧 `Exec Setting` / `RAG Setting` は本キーに統合されたため未使用（残っていても無視） |
| `Feedback` | フィードバック機能（「Chat タブのその他の機能」章の「フィードバック」） |
| `Details` | 詳細情報の表示 |
| `Analytics Knowledge` | 知識活用分析 |
| `Analytics Compare` | エージェント比較分析 |
| `WEB Search` | Web検索機能 |
| `Book` | Book（参考情報）機能 |
| `Download Md` | Markdownダウンロード |
| `Knowledge Explorer` | RAGデータ分析画面（後述） |
| `Scheduler` | スケジュール管理画面（バックグラウンドジョブの登録・編集・即時実行） |
| `Master Maintenance` | マスタの編集画面（後述「WebUI での編集」）。既定 `false` |
| `Agent Maintenance` | エージェントの編集画面（「エージェントの設定」の「WebUI での編集」）。既定 `false` |
| `Performance Explorer` | 会話の横断分析画面（旧キー `Agent Performance Explorer` も読む）。既定 `false` |
| `Evaluation` | 評価テスト画面。既定 `false` |
| `Support Eval` | サポートエージェントのテスト画面（Support Agent Test） |
| `Web API` | サイドバーの Web API（API サーバーの起動・停止） |
| `User Memory` | ユーザーメモリ（階層的ユーザー理解）の表示・保存・検証ループ |
| `User Memory Explorer` | ユーザーメモリ分析画面（横断/深掘り + メモリ接地対話、後述）。既定 `false` |
| `User Memory Layers` | （bool以外。配列）このユーザーが有効化する層 `["persona","nowaday","history"]` のサブセット。未設定なら `USER_MEMORY_DEFAULT_LAYERS` |

> Adminグループのユーザーは、上の表のメニューが全部 `true` になります。`Allowed` には外したいメニューだけ `false` で書いてください（`Allowed` が無くても全部使えます）。綴りを間違えた `false` は効かずにメニューが出たままになるので、Master Maintenance が知らないキーを警告します。

**Defaultsの設定項目：**

`Defaults` はログイン時にセッションへ適用される初期値です。ユーザーごとに好みの立ち上がり状態を保存できます。指定しなかったキーはアプリ全体のデフォルトが使われます。

主なキー: `Streaming Mode` / `Memory Use` / `Save Digest` / `Private Mode` / `RAG Query Gen` / `Meta Search` / `Magic Word` / `WEB Search` / `Web Search Guardrail` / `Include URL Subpages` / `Reference Knowledge` / `Diagrams` / `Emphasis` / `Match Input Language` / `Language` / `Speaking Style` / `Web Search Engine` / `Max Personas`。

> **Thinking 関連はエージェント側で管理**: `Thinking Mode` / `Thinking Targets` / `Max Thinking Turns` は Defaults ではなくエージェント JSON トップレベルの `THINKING` ブロックで指定します（ユーザー数が増えたときの管理煩雑さを避けるため）。詳細は [エージェントの設定 → THINKING](#thinkingエージェント単位の-thinking-mode-既定値) の項を参照。

```json
"THINKING": {
    "MODE": true,
    "TARGETS": ["Habit", "RAG Query", "Books", "Skills"],
    "MAX_TURNS": 1
}
```

**優先順位**: `agent.THINKING.<field>` > ハードコード fallback。エージェント切替 / セッション読み込み時に自動で再解決されます。

> WebUI 上でチェックを変更すれば、そのセッションの間はユーザー操作が優先されます。次回ログイン時にまた `Defaults` の値から始まります。

**パスワードについて：**
- 初回ログイン時にパスワードが平文の場合、自動的にbcryptハッシュ値に変換されて保存されます
- WebUIのログイン画面の「Change Password」タブからパスワードを変更できます

**Groupについて：**
- 配列形式（例: `["User"]`、`["Sales", "Marketing"]`）で**複数グループを指定可能**。後方互換のため文字列も受け付けます（内部で配列に正規化）
- 配列のいずれかが `"Admin"` の場合、全ユーザーのチャット履歴を閲覧でき、全エージェントが選択可能になります
- 個別のグループ名を設定すると、エージェント側で同じ `GROUP` が設定されたエージェントのみ選択可能になります（**OR一致**: 自分のグループのいずれかと一致するエージェントが対象）
- ログイン認証を有効にするには `system.env` で `LOGIN_ENABLE_FLG=Y` を設定してください
- ユーザーマスタを PostgreSQL に置くには `setting.yaml` の `MST_STORE_METHOD: "PostgreSQL"`（他のマスタと一緒に `digim_mst` へ。[マスタデータの保存バックエンド](#マスタデータの保存バックエンド) 参照）。旧方式の `LOGIN_AUTH_METHOD=RDB`（`digim_users` テーブル、カラム: `user_id`/`name`/`pw`/`group_cd[JSONB]`/`agent`/`allowed[JSONB]`/`defaults[JSONB]`）は `MST_STORE_METHOD` が `JSON` のときだけ効きます

#### ロールマスター

WebUI のメニュー（`Allowed`）・ログイン時の初期値（`Defaults`）・最初に開くエージェント（`Agent`）を、**グループごとにロールマスター（`roles` マスタ）で決められます**。ユーザーマスターには、グループの決まりと違う人の、違う項目だけを書けば済みます。

```json
{
    "Admin":   {"Name": "管理者"},
    "User":    {"Name": "一般利用者",
                "Allowed": {"RAG Management": false, "Knowledge Explorer": false},
                "Defaults": {"Streaming Mode": true}},
    "Analyst": {"Name": "分析担当",
                "Allowed": {"Performance Explorer": true, "Evaluation": true},
                "Agent": "agent_10Sample.json"}
}
```

- キーはグループ名です（ユーザーの `Group`、エージェントの `GROUP` と同じ名前）。中身は `Name`（表示名）/ `Allowed` / `Defaults` / `Agent` です。
- 保存先はほかのマスタと同じです（`MST_STORE_METHOD` が JSON なら `user/common/mst/roles.json`、PostgreSQL なら `digim_mst` の `roles` 行）。Master Maintenance の **Roles** で編集・検査でき、変更は各ユーザーの次のログインから効きます。

**決まり方**（項目ごとに、上から順に最初に値があるものを使います）

1. **ユーザー本人** — ユーザーマスターの `Allowed` / `Defaults` / `Agent`。`Agent` が `""`・`"DEFAULT"` なら値なしとします
2. **そのユーザーのグループのロール**（`Group` の順） — メニューは、どれか1つのロールが `true` なら使えます。`Admin` グループは、`Admin` ロールで `false` にしたもの以外の全メニューを `true` とします。`Defaults`・`Agent` は、先に書いたグループのロールの値を使います
3. **`DEFAULT_GROUP` のロール**（`system.env`、既定 `User`） — 全員の土台で、上で決まらなかった項目を埋めます。そのため、ロールには足したい・外したいメニューだけ書けば済み、ロールの無いグループの人は一般利用者と同じになります
4. **各メニューの既定値**（上の「Allowedの設定項目」の既定）

- ロールマスターが空（`{}`）なら、ロールは使われず、ユーザーマスターだけで決まります。
- 同梱の `sample_roles.json` の `User` ロールは、各メニューの既定値と同じ値にしてあります。運用ファイル（`roles.json`）が無いとこれを読みますが、誰のメニューも変わりません。一般利用者のメニューを絞りたいときは、`User` ロールのメニューを `false` にします。
- `User Memory Layers` は利用者が選んでユーザーマスターに保存される設定なので、ロールには書きません（書くと Master Maintenance が警告します）。
- `Agent` に書くエージェントは、そのグループが選べるもの（エージェントの `GROUP`）にします。選べないときは、今までどおり一覧の先頭のエージェントになります。
- マスタを PostgreSQL に置いている場合、`digim_mst` に `roles` の行ができるまでロールは使われません（今までと同じ動き）。Master Maintenance の Roles で保存すると行ができます。

#### プロンプトテンプレート

`prompt_templates.json` でプロンプトテンプレートと話し方スタイルを定義します。

- **PROMPT_TEMPLATE**: LLMへの指示の雛形（Normal Template, Chat Template 等）
- **SPEAKING_STYLE**: 口調の設定（丁寧語, 敬語, 武士語 等）

#### カテゴリマップ

`category_map.json` でフィードバックや分析で使用するカテゴリ名と表示色を定義します。

```json
{
  "Category": {
    "AI": "AI",
    "ビジネス": "ビジネス",
    "未設定": "未設定"
  },
  "CategoryColor": {
    "AI": "purple",
    "ビジネス": "blue",
    "未設定": "lightgray"
  }
}
```

### RAGデータの設定

RAGデータの構築は「データの準備」→「RAGマスターの設定」→「ベクトルDB生成」の3ステップです。

#### Step 1: データの準備

**CSVの場合（基本）：**

`user/common/csv/` にCSVファイルを配置します。UTF-8（BOM付き）で作成してください。

| ファイル | 主要カラム | 用途 |
|---------|-----------|------|
| `Sample01_Relations.csv` | name, type, aliases, domains, as_of, role, based_in, affiliation, related_event, related_topic | 人物・組織・出来事・テーマの関係（Knowledge / **Graph**） |
| `Sample02_Experience.csv` | create_date, category, title, experience | 幼少期からの人生・仕事の経験（Knowledge / Vector） |
| `Sample03_Impressions.csv` | create_date, subject, place, impression | 印象に残った発言・場所（Knowledge / Vector） |
| `Sample04_Tweets.csv` | create_date, media, tweet | 自分のつぶやき・ぼやき（Knowledge / Vector） |
| `Sample10_Articles.csv` | create_date, theme, publisher, title, summary | 過去に書いた記事の要旨（Book / Vector） |
| `Sample00_Feedback.csv` | title, category, create_date, memo ほか | フィードバックの保存先（知識ソースではない） |

> 日付カラムは **`create_date` という名前で `YYYY/M/D` 形式**にしてください。`get_chunk_csv` はこの列名を固定で参照しており、名前が違うと取込日時が現在時刻になり `META_SEARCH` の `DATE` 条件が効きません。

##### META_SEARCH（汎用メタ検索：期間 / カテゴリ / 数値 / 部分一致でボーナス）

KNOWLEDGE / BOOK の各 `DATA` 要素に `META_SEARCH.CONDITIONS[]` を書くと、支援エージェント `META_EXTRACT`（`agent_53MetaExtract.json`）がユーザークエリから各条件の値を 1 コールで抽出し、該当したチャンクに BONUS 倍率を乗せて類似度を調整します（`BONUS < 1` は boost、`> 1` は penalty。複数条件がヒットすると倍率が積み上がる）。旧形式 `"META_SEARCH": {"CONDITION":["DATE"],"BONUS":0.5}` は起動時に自動変換されるので既存 JSON は無修正で動きます。

```json
"META_SEARCH": {
    "CONDITIONS": [
        { "TYPE": "DATE",     "EXTRACTOR": "DATE",   "FIELD": "create_date_ts", "MATCH": "range",    "BONUS": 0.5 },
        { "TYPE": "CATEGORY", "EXTRACTOR": "PLACE",  "FIELD": "place",  "EXTRACTOR_HINT": "@auto", "MATCH": "in",       "BONUS": 0.7 },
        { "TYPE": "NUMBER",   "EXTRACTOR": "RATING", "FIELD": "rating", "EXTRACTOR_HINT": {"min":1,"max":5}, "MATCH": "range", "BONUS": 1.2 },
        { "TYPE": "TEXT",     "EXTRACTOR": "THEME",  "FIELD": "theme",  "MATCH": "contains", "BONUS": 0.7 }
    ]
}
```

| キー | 意味 |
|---|---|
| `TYPE` | 抽出型ラベル (`DATE` / `CATEGORY` / `NUMBER` / `TEXT`) — LLM プロンプトの解釈ヒント |
| `EXTRACTOR` | 抽出タスクの識別子（省略時は TYPE を採用）。同名エクストラクタは 1 コールに集約 |
| `FIELD` | Chroma のメタデータ列名（チャンク取り込み時に格納されている必要あり） |
| `EXTRACTOR_HINT` | LLM に渡す候補・レンジ情報。`"@auto"` を書くと ingestion 時に生成されるサイドカーから distinct 値を自動読み込み |
| `MATCH` | `range` / `in` / `equals` / `contains`。`contains` は Chroma WHERE でワイルドカードが使えないので post-filter で当てる |
| `BONUS` | 類似度距離への倍率。距離が小さいほど「似ている」ため **`BONUS < 1` は boost、`> 1` は penalty**。複数条件ヒットは積算 |

- **サブクエリは 1 本**: `range` / `in` / `equals` 条件を `$or` で束ねた WHERE 追加サブクエリ 1 本 + 通常クエリ。`contains` はサブクエリ結果に post-filter で BONUS を追加適用（`contains` のみで chunk を新規発掘したい場合はサブクエリ `n_results` が自動で拡張されます）
- **`@auto` サイドカー**: `save_rag_chunk_db` の末尾で対象 FIELD の distinct 値を集めて `<RAG_FOLDER_DB>/_meta_field_values/<DATA_NAME>.json` に保存。`UpdateRAG` すれば最新化される。UI から都度スキャンしないため runtime のオーバーヘッド無し
- **`META_EXTRACT` 未登録の場合**: SUPPORT_AGENT に `META_EXTRACT` が無いエージェントは、従来どおり `EXTRACT_DATE` が呼ばれ DATE のみサポートされます（後方互換）
- **抽出が読むのはユーザーの質問だけ**: Web検索の結果や前のステップの出力（プラクティスのチェーン2段目以降の入力など）は渡しません。そこに出てくる日付まで期間として抽出され、「昨日のこと」と聞いても何年分もの範囲になっていたためです。プラクティスのどのステップでも、ターンの最初の質問から抽出します。DATE は「質問が対象にしている期間」だけを、相対表現（昨日・先週・最近など）は現在日時から最小の範囲で返すよう、`prompt_templates` の `Meta Extract` に規則を書いています
- **エージェント自身の経歴は、プロフィールと知識から期間にする**: 「大学の頃」「ポルトガルに行ったとき」のように、エージェント（ペルソナ）自身の出来事を日付でなく出来事で指した質問は、`META_EXTRACT` の `INHERIT` で渡した誕生日（`PERSONALITY.BIRTHDAY`）・キャラクター設定・KNOWLEDGE・BOOK からその時期を読み取って DATE にします（年齢や学年は誕生日から年に直す）。知識に出てくるだけの日付は期間にしません。BOOK（ライフログなど）は `INHERIT.BOOK` で渡したものを読みます。例: `{"AGENT_FILE": "agent_53MetaExtract.json", "INHERIT": {"PERSONALITY": ["CHARACTER", "BIRTHDAY"], "KNOWLEDGE": ["Identity", "Experience"], "BOOK": ["History"]}}`

> ナレッジグラフのソースCSVも `user/common/csv/` に置けます。`mapping.json` の `FILE` は**グラフフォルダ基準の相対パス**として解決されるので、`"FILE": "../../../csv/Sample01_Relations.csv"` と書けば `user/common/csv/` を参照できます（サンプルはこの形）。グラフフォルダの中に `source/` を作って置く形でも構いません。

**Notionの場合（オプション）：**

`system.env` に以下を設定した上で、`notion_db.json` にNotionデータベースIDを定義します。

```env
NOTION_VERSION=2022-06-28
NOTION_TOKEN=NotionのインテグレーションAPIキー
NOTION_MST_FILE=notion_db.json
```

```json
{
  "データベース名": "NotionデータベースID"
}
```

#### Step 2: RAGマスターの設定

`rags.json` でRAGデータソースを定義します。

**CSVの場合：**

```json
{
  "Sample02_Experience": {
    "active": "Y",
    "input": "csv",
    "data_type": "chromadb",
    "bucket": "Sample02_Experience",
    "data_name": "経験（幼少期からの人生と仕事）",
    "file_path": "user/common/csv/",
    "file_name": "Sample02_Experience.csv",
    "field_items": ["create_date", "category", "title", "experience"],
    "category_items": [],
    "title": ["create_date", "title"],
    "key_text": ["category", "title", "experience"],
    "value_text": ["experience"]
  }
}
```

**Notionの場合**

```json
{
  "NotionDB_Name": {
    "active": "Y",
    "input": "notion",
    "data_type": "chromadb",
    "bucket": "NotionDB_Name",
    "data_name": "表示名",
    "item_dict": {"プロパティ名": "内部キー名"},
    "chk_dict": {"確定Chk": true},
    "date_dict": {"タイムスタンプ": "create_date"},
    "category_dict": {"カテゴリ": "category"}
  }
}
```

| 項目 | 説明 |
|------|------|
| `active` | `Y` で有効 |
| `input` | データ取得元（`csv` または `notion`） |
| `data_type` | 保存先（`chromadb`） |
| `bucket` | ChromaDBのコレクション名 |
| `file_name` | CSVファイル名（リストで複数指定可） |
| `field_items` | 使用するCSVカラム |
| `title` | 表示タイトルに使用するフィールド |
| `key_text` | 検索用テキスト（Embeddingインデックスに使用） |
| `value_text` | 参照用テキスト（回答生成時に参照） |
| `category_items` | カテゴリフィルタ条件（後述） |

**Private Mode（RAGデータの公開制御）：**

RAGデータに `private` フラグを設定できます。`private: true` のデータは、実行時に Private Mode が有効な場合に検索対象から除外されます。

**Notionの場合** — `item_dict` にプロパティを指定:

```json
"item_dict": {
  "db": "Sample02_Experience",
  "title": {"名前": "title"},
  "private": {"非公開": "chk"}
}
```

上記の場合、Notionの「非公開」チェックボックスプロパティの値（`true`/`false`）がそのままRAGデータの `private` フラグになります。

固定値を設定する場合（全レコードを非公開にしない）:

```json
"private": false
```

**CSVの場合** — `field_items` に `"private"` 列を追加:

```json
"field_items": ["speaker", "situation", "quote", "private"]
```

CSV内の `private` 列に `True` / `False` を記載します。

> `private` フラグが未設定のデータは自動的に `false`（公開）として扱われます。既存データへの影響はありません。

> **Notion プロパティが空でもページはスキップされません**: `item_dict` の中で `"select"` / `"date"` 型のプロパティを指定しても、そのプロパティが Notion 側で未設定のページは値が `""` として取り込まれます (以前は `None` を返してページ全体がスキップされていました)。任意カテゴリや任意日付を持つデータベースでも、他の必須フィールドさえ揃っていれば取り込めます ([DigiM_Notion.py `get_select_by_id` / `get_date_by_id`](DigiM_Notion.py))。

**category_items によるデータのフィルタリング：**

`category_items` を指定すると、対象CSVデータの特定カラムの値でフィルタリングができます。複数条件はAND条件として適用されます。

```json
"category_items": [
  {"RAG_Category": ["memo"]},
  {"category": ["Feedback"]}
]
```

上記の場合、`RAG_Category` カラムが `"memo"` かつ `category` カラムが `"Feedback"` のレコードのみがRAGに登録されます。

#### Step 3: ベクトルDBの生成

WebUIのサイドバー **RAG** セクションから「**Update RAG Data**」ボタンを実行すると、データが読み込まれ ChromaDB にベクトルデータが生成されます。

> 初回実行時は全件のベクトル化が行われます。2回目以降は、`title` / `key_text` / `value_text` に変更があるデータのみ再ベクトル化され、それ以外のフィールド変更はメタデータのみ更新されます。

> **API の利用料：** 埋め込みの作成には API の利用料（トークン課金）がかかります。初回は全件分、2回目以降は変更のあったデータの分です。Update RAG Data は有効な RAG を全部まわすので、1件だけ足したいときも、関係ない RAG の分の処理時間と利用料がかかることがあります。グラフRAGのレーンB（LLM 抽出）は、元データが変わると全行を LLM に投げ直すため、行数に比例して LLM の利用料もかかります。

> **Private Mode の利用：** WebUIのチャット入力欄付近にある「Private Mode」チェックボックスをONにすると、`private: true` が設定されたRAGデータが検索対象から除外されます。APIからは `"private_mode": true` パラメータで制御できます。既存データに一括で `private: false` を付与するマイグレーションは以下のコマンドで実行できます:
>
> ```python
> import DigiM_Context as dmc
> dmc.migrate_add_private_flag()
> ```

#### ページインデックスRAG（pageindex型）

ベクトル検索ではなく、LLMがページ一覧から関連ページを選択する方式のRAGです。構造化されたドキュメント（システムガイド、ノウハウ集等）に向いています。

**rags.json での定義例（Notionから取り込む場合）：**

```json
{
  "AIUCStandard": {
    "active": "Y",
    "input": "notion",
    "data_type": "pageindex",
    "data_name": "NotionDB",
    "bucket": "AIUCStandard",
    "item_dict": {
      "book": {"ブック名": "select"},
      "id": {"ID": "rich_text"},
      "title": {"タイトル": "rich_text"},
      "create_date": {"タイムスタンプ": "date"},
      "category": {"カテゴリ": "select"},
      "summary": {"サマリー": "rich_text"},
      "tags": {"タグ": "multi_select"},
      "url": ""
    },
    "chk_dict": {
      "確定Chk": true,
      "ブック名": "AIプロダクト「基本の型」",
      "RAGChk": false
    },
    "date_dict": {},
    "category_dict": {},
    "fin_flg": {
      "RAGChk": true
    }
  }
}
```

| item_dictキー | `_index.json` への反映先 |
|---------------|-------------------------|
| `book` | `BOOK.title`（ブック名） |
| `id` | `PAGES[].id`（同時に `{id}.md` のファイル名） |
| `title` | `PAGES[].title` |
| `create_date` | `PAGES[].timestamp` |
| `summary` | `PAGES[].summary` |
| `tags`（multi_select） | `PAGES[].tags`（配列） |
| `category` | `PAGES[].category` |

| chk_dictの値型 | Notion側のフィルタ |
|---------------|--------------------|
| `true` / `false` | checkboxプロパティ |
| 文字列 | selectプロパティ（`equals` 一致） |

「Update RAG Data」を実行すると、`user/common/rag/pages/{bucket}/` 配下に各ページの `.md` ファイル（Notionページ本文がMarkdown風に変換されて格納）と `_index.json`（ページインデックス）が自動生成されます。

- `id` が重複する場合は上書き更新
- `sort_order` は `id` から動的に算出（例: `"1-0"→100`, `"1-2-3"→10203`）
- 登録完了後は `fin_flg` で指定したNotionプロパティ（例: `RAGChk`）を `true` に更新

ページデータを手動で配置する場合は、以下の構造で作成します：

```
user/common/rag/pages/DigiMPGSystemGuide/
├── _index.json    # BOOK + PAGES一覧
├── 0-1.md         # 各ページの本文
├── 1-1.md
└── ...
```

`_index.json` の構造：

```json
{
  "BOOK": {
    "title": "コンサルティングノウハウ"
  },
  "PAGES": [
    {
      "id": "1-1",
      "title": "外部環境分析（PEST・5Forces）",
      "timestamp": "2026-04-01",
      "summary": "マクロ環境をPEST分析、業界構造を5Forces分析で把握する手法",
      "tags": ["戦略", "PEST", "5Forces"],
      "category": "戦略立案",
      "sort_order": 101
    }
  ]
}
```

エージェントのBOOKに `"RETRIEVER": "PageIndex"` で設定すると、WebUIのBOOKセクションから選択できます（詳細はBOOKの項を参照）。

##### Excelソースからのページインデックス生成

Notion以外に、Excelファイル（1行=1ページ）からもページインデックスを生成できます。`source_dir` 配下にExcelと本文用テキストファイル（`.txt`/`.md`）を一緒に格納する形です。

```json
{
  "DigiMPGSystemGuide": {
    "active": "Y",
    "input": "excel",
    "data_type": "pageindex",
    "data_name": "DigiMPGSystemGuide",
    "bucket": "DigiMPGSystemGuide",
    "source_dir": "user/common/csv/pageindex/DigiMPGSystemGuide",
    "source_file": "DigiMPGSystemGuide.xlsx",
    "sheet": "pages",
    "item_dict": {
      "book": "ブック名",
      "id": "ID",
      "title": "タイトル",
      "summary": "サマリー",
      "tags": "タグ",
      "category": "カテゴリ",
      "body": "本文"
    }
  }
}
```

- `item_dict` の値は **Excelの列名**。`book`/`id`/`title`/`summary`/`tags`/`category`/`body` の各キーに列名を割り当てる
- `tags` 列はカンマ（`,`）または縦棒（`|`）区切りの文字列を配列に変換
- **`body` セルの解決ロジック**：
  - セル値が `source_dir` 配下に存在する `.txt`/`.md` ファイル名と一致 → そのファイル本文を取り込む
  - 一致しなければ → セル値自体を本文として使用（短文向け）
  - パストラバーサル防止のため、区切り文字（`/`/`\\`/`..`）を含む値はインライン扱い

フォルダ構成例：
```
user/common/csv/pageindex/DigiMPGSystemGuide/
├── DigiMPGSystemGuide.xlsx   # 1行1ページのインデックス
├── 0-1.md                    # body列に "0-1.md" と書かれていれば参照
├── 1-1.md
├── 2-1.md
└── ...
```

「Update RAG Data」を実行すると、`user/common/rag/pages/{bucket}/` に `_index.json` と各ページの `.md` が生成されます（Notion由来と同じ出力形式）。

##### ページインデックスのローカルダウンロード（Page Index Export）

WebUIのサイドバー **RAG Management → Page Index Export** から、既存のページインデックス（Notion由来・Excel由来問わず）を **Excel + 個別.mdファイルのZIP** としてダウンロードできます。

- 出力Excelの書式は `input: "excel"` のインポート互換（`body` 列はファイル名参照）
- ZIP内構造: `{bucket}/{bucket}.xlsx` + `{bucket}/{id}.md`
- ローカルでExcel編集 → `user/common/csv/pageindex/{bucket}/` に展開し直して再インポート、というオフライン編集ワークフローに使える

#### グラフRAG（graph型）

> グラフを手で設計する方法（何をノードにするか、検索で引ける形にするコツ、サンプルの駒木乃英人を使った例）は [ナレッジグラフの書き方ガイド](docs/KNOWLEDGE_GRAPH_GUIDE.md) にまとめています。
>
> テキストを渡すとグラフ列の JSON を作ってくれる Claude 用の Skill も同梱しています：[docs/SKILL_KNOWLEDGE_GRAPH.md](docs/SKILL_KNOWLEDGE_GRAPH.md)。Claude Code では `.claude/skills/digim-knowledge-graph/SKILL.md` として置くと、「ナレッジグラフを作って」と頼むだけで使われます（claude.ai では、そのフォルダを zip にして Skills にアップロード）。

エンティティ（実体）と述語付きエッジだけを持つ**純構造の知識グラフ**を専用フォルダ (`user/common/rag/graph/{DATA_NAME}/graph.json`) にビルドし、`RETRIEVER: "Graph"` を指定した KNOWLEDGE / BOOK から参照します。本文チャンクはグラフに持たず、Vector RAG (ChromaDB) を**併置**して役割分担する設計 (→ 詳細は [Graph型 KNOWLEDGE / BOOK](#graph型-knowledge--bookgraphrag検索) 章)。

**rags.json での定義例（Notion 増分ビルド）：**

同じ Notion DB を ChromaDB 側と graph 側の両方に接続する典型パターン。graph 側は **`data_type: "graph"`** と **`file_path`** (graph フォルダの絶対 or リポジトリ相対パス) が必須。

```json
"Sample01_Relations_Notion": {
  "active": "Y",
  "input": "notion",
  "data_type": "graph",
  "data_name": "NotionDB",
  "bucket": "Sample01_Relations_Notion",
  "file_path": "user/common/rag/graph/sample01_relations_notion/",
  "extractor_agent": "agent_56GraphExtract.json",
  "item_dict": {
    "db": "Sample01_Relations_Notion",
    "title":       {"名前": "title"},
    "create_date": {"タイムスタンプ": "date"},
    "key_text":    [{"メモ": "rich_text"}],
    "value_text":  {"メモ": "rich_text"},
    "category":    {"カテゴリ": "select"},
    "private":     {"プライベートChk": "chk"}
  },
  "chk_dict":     { "確定Chk": true },
  "date_dict":    {},
  "category_dict":{ "RAGカテゴリ": "relations" },
  "fin_flg":      {}
}
```

| 項目 | 説明 |
|------|------|
| `data_type` | `graph` を指定。retriever 側は `resolve_graph_dir()` がここを見て graph フォルダを解決 |
| `file_path` | graph フォルダ (`graph.json`/`mapping.json`/`dictionary.json`/`source/` の親) |
| `extractor_agent` | Lane B (LLM 抽出) で使うサポートエージェント (既定: `agent_56GraphExtract.json`) |
| `chk_dict` | Notion 側のプル条件。ChromaDB エントリと **RAGChk を共有しない** ため graph 側は `確定Chk` のみ、または Notion に別カラム (例: `GraphChk`) を作って分離 |
| `fin_flg` | 完了フラグの Notion 側書き戻し。graph は `graph.json.edge.source_ids` を突合キーに **自己 dedup** するため空 `{}` でも冪等 |

**Step 1: フォルダ準備**

CSV バッチ (Lane A) を使う場合は構造化 CSV を用意し、`mapping.json` に列 → entity/relation/prop のマッピングを書きます。CSV の置き場所は自由で、`mapping.json` の `SOURCES[].FILE` がグラフフォルダ基準の相対パスとして解決します (サンプルは `../../../csv/Sample01_Relations.csv` で `user/common/csv/` を参照)。Notion 直接取り込みだけなら CSV は不要 (上記 rags.json + `dictionary.json` (エイリアス正規化 + シード + prop_schema) を用意)。サンプル一式は `user/common/rag/graph/Sample01_Relations/` に同梱。

**Step 2: 初回ビルド (CLI)**

Notion 直接 or 大規模データからの初回ビルドはバッチ実行が推奨:

```bash
# Lane A のみ (LLM 不要、CSV から決定的に構築)
python3 DigiM_GraphBuilder.py user/common/rag/graph/{DATA_NAME}

# Lane B (LLM 抽出) 込み + ノード埋め込み生成
python3 DigiM_GraphBuilder.py user/common/rag/graph/{DATA_NAME} --use-llm --embed
```

**Step 3: 以降の増分同期**

サイドバーの **`Update RAG data`** ボタンで、`data_type: "graph"` + `input: "notion"` のエントリは Notion → graph への **増分 upsert** が実行されます:
- 各 Notion ページの `page_id` を `graph.json` の `edge.source_ids` に既出かどうか照合
- **既 ingested はスキップ** (LLM 呼び出しなし) → 新規ページのみ抽出
- 抽出結果を既存 graph に `upsert_node` / `upsert_edge` で追記 → `save_graph_atomic` で原子的保存
- `fin_flg` を指定していれば Notion 側にも書き戻し (省略時は上記 dedup に任せる)

**Step 4: 削除**

サイドバー **`Delete Graph DB`** multiselect + ボタンで `graph.json` のみ削除 (mapping/dictionary/source は残るのでリビルド可)。UI 上の論理削除（各ノード/エッジの `active=N` フラグ）は Knowledge Explorer の「概要・メンテ」タブから編集できます。

### エージェントの設定

`user/common/agent/` 配下にエージェント定義JSONを配置します。`agent_10Sample.json` をコピーしてカスタマイズするのが推奨です。サンプルエージェントも実際に LLM の API を呼びます。既定のエンジンは OpenAI の GPT なので `OPENAI_API_KEY` が、ほかのエンジンを選ぶときはそのキーが要り、チャットのたびに利用料がかかります。

##### ファイル名の番号帯

`agent_<2桁><Name>.json`。番号帯は **「配布物か私物か」** と **「派生は generic + 20」** の2軸で決まります。

| 帯 | 役割 | git |
|---|---|---|
| `0X` | メインエージェント本体（`0A` = API 版） | 私物 |
| `1X` | Sample／テンプレート | 配布 |
| `2X` | ユーザーに見える汎用エージェント（`20Default` `21EthicalCheck` `22SenryuSensei` `23DataAnalyst` `24ArtCritic` `25CompareTexts`） | 配布 |
| `4X` | **2X の派生**（`41DigiMEthicalCheck`） | 私物 |
| `5X` | **知識の取得と解釈（RAG パイプライン）** — `50Thinking` `53MetaExtract` `54ExtractDate` `55PageIndexSearch` `56GraphExtract` `57KnowledgeInterpret`（`51` `52` `58` `59` は予約）<br>**`5A` 以降は RAG クエリ生成の専用ブロック** — `5ARAGQueryGenerator` `5BFactQueryGenerator` …（切り口ごとに増える想定なので連番で伸ばす） | 配布 |
| `6X` | **対話・セッション・人格** — `60DialogDigest` `61SessionName` `62SessionSummary` `64PersonaMerge` `65PersonaSelector` `66UserMemoryPersona` `67UserMemoryNowaday` `68UserMemoryHistory` `69Evaluation`（`63` は予約） | 配布 |
| `7X` | **5X の派生**（`70DigiMThinking` `74DigiMExtractDate` `77DigiMKnowledgeInterpret` `78DigiMKnowledgeUsageSelector` `7ADigiMRAGQueryGenerator`） | 私物 |
| `8X` | **6X の派生**（`83DigiMCitationInject`） | 私物 |
| `AX` / `RX` | 他人格エージェント / シリーズ物 | 私物 |

「私物」の帯は `.gitignore` で除外されているので、**各ユーザーが自分の派生エージェントを自由に置ける枠**です。帯が埋まったら `5A` `6A` のように16進サフィックスで伸ばします（`0A` の前例に倣う）。**派生の対応は「先頭桁 +2、2文字目は据え置き」**（`50`→`70`、`5A`→`7A`、`63`→`83`）。

> **リネーム時の後方互換**: 支援エージェントをリネームすると、保存済みセッションの `setting.agent_file` や、他ユーザーの私物エージェントの `SUPPORT_AGENT` 参照が壊れます。`DigiM_Agent.AGENT_FILE_ALIASES`（旧名 → 新名）に登録すると、ファイルが見つからないときだけ自動で読み替えられます。2026-08 の番号帯再編分は登録済みです。

#### WebUI での編集（Agent Maintenance）

`Allowed["Agent Maintenance"]` が `true` のユーザーには、画面上部の切り替えに **Agent Maintenance** が出ます（既定 `false`）。すべてのエージェントファイルを、`GROUP` や `DISPLAY` に関係なく編集できます。

- **Section** で `PERSONALITY` や `KNOWLEDGE` などのキーごとに編集します。さらに **Part** で、RAG 1件・モデル1つ・SKILL 1つといった単位に絞れます。**Whole file** ではファイル全体を編集します。
- **書き換わるのは保存した部分だけ**です。ほかの行の書式（インデントや改行）はそのまま残ります。
- 必須でないキー（`BOOK` / `THINKING` / `GROUP` など）は、追加（**+ Add section**）と削除（**Remove section**）ができます。
- 保存の前に検査し、エラーがあれば保存しません。例: 必須キーの欠け、同じキーの二重書き、`ENGINE` の `DEFAULT` が存在しないモデル、`FEEDBACK` の `FEEDBACK_ITEM_LIST` の欠け、`SKILL` の `PHASE` と `MERGE` の組み合わせ、ほかのエージェントと同じ `DISPLAY_NAME`。参照先のファイルやマスタが無いときなどは警告を出します。
- **開いた後にファイルが変わっていたら保存しません**（別のユーザー、別のタブ、エディタでの編集）。**Reload** で読み直してから編集し直します。
- 保存の前に、それまでの版を `user/common/agent/_backup/<エージェント>/` に書きます（各エージェント最新30件、git の対象外）。**Backups** から選んで戻せます。
- **New agent** で、開いているエージェントをコピーして新しいファイルを作れます。既にある名前と、リネーム前の旧名は使えません。
- **Update icons** で、そのエージェント本体とペルソナのアイコンを読み直します（Notion のペルソナ一覧と画像も取り直します）。いま使っているアイコンを、どこから取ったか（`character_icon` / `character_image` / `PERSONALITY.ICON`）と一緒に並べ、開いている全員のチャットの吹き出しも、再読み込みなしで次の操作から新しいアイコンになります。Notion でアイコンを差し替えたときに使います。
- 名前の変更と削除はできません（保存済みセッション・プラクティス・ほかのエージェントがファイル名で参照しているため）。使わなくなったものは `DISPLAY` を外して隠します。
- 反映は次のターンからです。番号帯 `1X` / `2X` / `5X` / `6X` は配布物なので、変更は git の差分に出ます（画面にも表示されます）。`CHARACTER` に指定したテキストファイルとペルソナの xlsx は、この画面では編集できません。

#### PERSONALITY（性格設定）

エージェントの人格を定義します。値が未設定 (空文字 / キー未定義) のフィールドはシステムプロンプトに出力されないので、支援エージェント等では最小限のみ書けばOK。

```json
"PERSONALITY": {
  "SEX": "男性",
  "BIRTHDAY": "12-May-1986",
  "IS_ALIVE": true,
  "NATIONALITY": "Japanese",
  "BLOOD_TYPE": "O",
  "RESIDENCE": "東京",
  "HEIGHT": "176cm",
  "WEIGHT": "68kg",
  "FOOT_SIZE": "27cm",
  "DOMINANT_HAND": "右",
  "DOMINANT_FOOT": "左",
  "HAIRSTYLE": "無造作な黒髪",
  "GLASSES": "取材時のみ",
  "FAMILY": ["母・駒木乃佳代", "継父・駒木乃真吾（バー Cielo 経営）", "独身"],
  "PERSONAL_COLOR": "インディゴ(Indigo)／パーソナルマークは8を回した∞",
  "BIG5": {
    "Openness": 0.9,
    "Conscientiousness": 0.5,
    "Extraversion": 0.4,
    "Agreeableness": 0.6,
    "Neuroticism": 0.5
  },
  "LANGUAGE": "Japanese",
  "SPEAKING_STYLE": "Polite",
  "CHARACTER": "Sample_Eight.txt"
}
```

| 項目 | 型 | 説明 |
|------|----|------|
| `SEX` / `BIRTHDAY` / `IS_ALIVE` / `NATIONALITY` | str / str / bool / str | 基本属性 |
| `BLOOD_TYPE` / `RESIDENCE` / `HEIGHT` / `WEIGHT` / `FOOT_SIZE` | str | 身体・住居属性（血液型 / 居住地 / 身長 / 体重 / 足のサイズ） |
| `DOMINANT_HAND` / `DOMINANT_FOOT` | str | 利き手 / 利き足 |
| `HAIRSTYLE` / `GLASSES` | str | 髪型 / メガネ有無 |
| `FAMILY` | list[str] | 家族構成 (`["妻1人", "子供2人"]` 等) |
| `PERSONAL_COLOR` | str | パーソナルカラー（例: `"インディゴ(Indigo)"`） |
| `BIG5` | dict | `Openness` / `Conscientiousness` / `Extraversion` / `Agreeableness` / `Neuroticism` を 0.0〜1.0 で指定 (ネストされた dict) |
| `LANGUAGE` | str | 使用言語 |
| `SPEAKING_STYLE` | str | プロンプトテンプレートの `SPEAKING_STYLE` キー |
| `CHARACTER` | str | `user/common/agent/character/` 配下の `.txt` / `.md`、または直接記述 |
| `VOICE` | dict | 読み上げの声（`VOICE_NAME` / `BY_ENGINE`）。`ENGINE.TTS` があるときだけ使う（下の ENGINE の TTS を参照） |

**WebUI ランタイム上書き — Personality Override**: Chat 画面の User Memory expander の直上に **Personality Override** expander があり、その会話だけ有効な PERSONALITY 上書きが可能（エージェント JSON は変更しない）。編集した項目のみ `overwrite_items["PERSONALITY"]` に詰めて `update_dict` の deep-merge で反映されるので、`BIG5` / `CHARACTER` などの未編集フィールドは JSON 既定値を保つ。BIG5 は 5 特性を1つでも変更した場合は全 5 値をまとめて上書き（部分マージ時の混在を防ぐ）。

**WebUI ランタイム上書き — Temporary Override**: Personality Override の直下に **Temporary Override** expander があり、`HABIT` / `KNOWLEDGE` / `BOOK` / `SKILL.TOOL_LIST` の各エントリをこの会話だけ有効／無効に切り替えられます（エージェント JSON は変更しない）。チェックボックスの初期状態は各 JSON エントリの `ACTIVE` 既定値（省略時は `true`）。JSON 側で `ACTIVE: false` としたエントリを一時的に復活させる方向にも使えます。実装は編集された差分だけを `overwrite_items` に詰めて `dmu.update_dict` の deep-merge で反映し、`DigiM_Agent.set_property` の ACTIVE フィルタが `self.habit` / `self.knowledge` / `self.book` / `self.skill` にだけ効くので `self.agent` の生 JSON 構造は保たれる（=再有効化のフィールドが失われない）。

**JSON レベルの `ACTIVE` フラグ**: `ENGINE.LLM.<engine名>` / `ENGINE.IMAGEGEN.<engine名>` / `HABIT.<name>` / `KNOWLEDGE[]` / `BOOK[]` の各 dict に `"ACTIVE": false` を書くと、その要素は永続的に非アクティブ扱い（既定は `true`）。`SKILL.TOOL_LIST` は文字列配列なので `SKILL.INACTIVE_TOOLS: [...]` でブロックリストを別に持たせます。ランタイムは `DigiM_Agent` のロード時に `ACTIVE` を判定し、非アクティブなものは HABIT の magic-word マッチや RAG リトリーバの走査対象から外れます。`HABIT.DEFAULT` は常にアクティブ扱い（`ACTIVE: false` を書いても無視）。

**ペルソナからの継承**: TheRound や Sample_personas の Excel (`personality` セル) にも同じ JSON を書けば、ペルソナ切替時にそのままエージェントの `PERSONALITY` として展開されます (`_apply_persona` は persona.personality で全置換)。

#### ENGINE（LLMエンジン設定）

**LLM（テキスト生成）：**

```json
"ENGINE": {
  "LLM": {
    "DEFAULT": "GPT-4.1-mini",
    "GPT-4.1-mini": {
      "MODEL": "gpt-4.1-mini",
      "API": "OpenAI",
      "FUNC": "generate_response_T_gpt"
    }
  }
}
```

`DEFAULT` に指定したキー名のモデルが使用されます。WebUIからも切り替え可能です。

| API | FUNC | 対応モデル例 |
|-----|------|------------|
| OpenAI | `generate_response_T_gpt` | GPT-4.1, GPT-4.1-mini 等 |
| Google | `generate_response_T_gemini` | Gemini-3.5-Flash, Gemini-3.1 等 |
| Anthropic | `generate_response_T_claude` | Claude-Sonnet-4.5, Claude-Haiku 等 |
| XAI | `generate_response_T_grok` | Grok-4 等。`PARAMETER.reasoning_effort`（`low` / `medium` / `high`）で推論量を指定できる。grok-4.7 などの推論モデルは未指定だと、長い回答の前に数分考えることがある（推論は表示されず、出力トークンとして課金される） |
| **Azure OpenAI** | `generate_response_T_azure_openai` | Azure OpenAI Service 上の gpt-* デプロイ（`MODEL`にデプロイ名を指定） |
| **Azure AI Foundry** | `generate_response_T_azure_foundry` | Foundry 上の **Claude / Gemini / Llama 等**のデプロイ（`MODEL`にデプロイ名を指定） |
| **Amazon Bedrock** | `generate_response_T_bedrock_openai` | Bedrock 上の **OpenAI GPT** モデル（Responses API）。`MODEL` は推論プロファイル or モデルID |
| **Amazon Bedrock (ChatCompletions)** | `generate_response_T_bedrock_openai_chatcompletion` | Bedrock 上の **GPT OSS**（bedrock-runtime では Responses 非対応のため） |
| **OpenAI 互換 API** | `generate_response_T_openai_compatible` | OpenAI の Chat Completions と同じ形で呼べる他社の API（**Sakana AI の Fugu**、**Meta の Muse** など）。接続先は `BASE_URL`、キーは `API_KEY_ENV` に書いた環境変数名で指定 |

**Azure AI Foundry の利用（Claude / Gemini 等を Azure 上で動かす）**

Claude や Gemini は Azure OpenAI Service ではなく **Azure AI Foundry**（Models-as-a-Service）で提供されます。**別リソース・別エンドポイント**です。

```env
AZURE_AI_ENDPOINT="https://<resource>.services.ai.azure.com"
AZURE_AI_API_KEY="<API key>"
AZURE_AI_API_VERSION="2024-05-01-preview"
```

エージェント JSON では `FUNC_NAME` に `generate_response_T_azure_foundry` を指定し、`MODEL` に **Foundry のデプロイ名**を入れます。

```json
"Claude-Sonnet-Foundry": {
    "NAME": "Claude-Sonnet-Foundry",
    "FUNC_NAME": "generate_response_T_azure_foundry",
    "MODEL": "claude-sonnet-4-5",
    "PARAMETER": {"max_tokens": 8000},
    "TOKENIZER": "tiktoken",
    "MEMORY": {"limit": 8000, "role": "both", "priority": "latest", "similarity_logic": "cosine", "digest": "Y"},
    "ACTIVE": true
}
```

Foundry は OpenAI 互換の chat completions を `<endpoint>/models` で提供するため、**1つの関数で Claude も Gemini も Llama も扱えます**（モデルごとの SDK は不要）。ベンダー直の `generate_response_T_claude` / `generate_response_T_gemini` は**そのまま併存**するので、同じエージェント内に直接続と Foundry 経由の両方を並べて選択できます。

> **注意**
> - `TOKENIZER` は `tiktoken` を指定してください。`gemini` を指定すると Google へ直接トークン数を問い合わせるため、Foundry のデプロイ名では解決できません。
> - 画像入力は、テキスト専用モデルが multimodal 形式を拒否するため、添付があるときだけ配列形式で送る実装になっています。
> - ストリーミングはモデルによって挙動が異なる場合があります。うまくいかない場合は `EXECUTION_DEFAULTS.STREAM_MODE` を `false` にしてください。

**OpenAI 互換 API の利用（Sakana AI の Fugu、Meta の Muse など）**

OpenAI の Chat Completions と同じ形で呼べる API は、`generate_response_T_openai_compatible` で使えます。接続先とキーはエンジンごとに書くので、提供元を足すときにコードの変更はいりません。

```env
SAKANA_API_KEY="<API key>"
```

```json
"Fugu-Max-v2": {
    "NAME": "Fugu-Max-v2",
    "FUNC_NAME": "generate_response_T_openai_compatible",
    "MODEL": "fugu-max-v2.0",
    "BASE_URL": "https://api.sakana.ai/v1",
    "API_KEY_ENV": "SAKANA_API_KEY",
    "PARAMETER": {},
    "TOKENIZER": "tiktoken",
    "MEMORY": {"limit": 10000, "role": "both", "priority": "latest", "similarity_logic": "cosine", "digest": "Y"},
    "ACTIVE": true
}
```

- `BASE_URL`（必須）: API のベース URL。ここに `/chat/completions` を付けて呼びます。
- `API_KEY_ENV`: キーを書いた `system.env` の項目名（省略時は `OPENAI_API_KEY`）。キーは、プロセスに無ければ呼び出しのたびに `system.env` から読み直すので、あとから書いたキーも再起動なしで使えます。空や `<APIKey>` のような仮の値のままなら、未設定のエラーになります。
- `TIMEOUT`（任意）: 秒数。`PARAMETER` はそのままリクエストに渡ります。
- 画像は、添付があるときだけ配列形式で送ります（Foundry と同じ）。

> Meta の Muse（Model API）も同じ形で使えます：`BASE_URL` は `https://api.meta.ai/v1`、キーは `META_MODEL_API_KEY`、`MODEL` は `muse-wonder-1.0` / `muse-spark-1.3` / `muse-ember-1.1` など（どれも `reasoning_effort` を受け付ける）。Muse Wonder は推論量 `reasoning_effort` の既定が `max`（最大）なので、`PARAMETER` で `"reasoning_effort": "medium"` などに下げると応答が速くなります。
>
> Sakana AI の Fugu は、複数のモデルを裏で組み合わせて答えるモデルです。応答時間とトークン数は普通のモデルより揺れやすいと考えてください。EU/EEA では提供されていません。`MODEL` に渡すモデル名は Sakana AI のコンソールで確認してください。

**Azure OpenAI Service の利用**

`system.env` に `AZURE_OPENAI_ENDPOINT` / `AZURE_OPENAI_API_KEY` / `AZURE_OPENAI_API_VERSION`（既定 `2024-12-01-preview`、gpt-5系で必要）を設定。エージェントJSONの`MODEL`はAzure上のdeployment名を入れます。`PARAMETER.api_version`で**エンジン単位の上書き**（例: gpt-5系のみ新版APIを使う）も可能。`gpt-5*` / `o1` / `o3` / `o4` 系では `max_tokens` → `max_completion_tokens` に自動変換されます:

```json
"GPT-Azure": {
  "NAME": "GPT-Azure",
  "FUNC_NAME": "generate_response_T_azure_openai",
  "MODEL": "my-gpt5-deployment",
  "PARAMETER": {"api_version": "2025-04-01-preview"},
  "TOKENIZER": "tiktoken",
  "MEMORY": {"limit": 10000, "role": "both", ...}
}
```

画像生成も同様に `generate_image_azure_dalle` で Azure 上の `gpt-image-1`/`dall-e-3` deployment を使えます。

**Amazon Bedrock の利用（OpenAI GPT を AWS 上で動かす）**

Bedrock も OpenAI 互換のエンドポイントを提供するため、**Azure Foundry と同じく base_url の差し替えだけ**で動きます。ただしキーは **Bedrock の API キー**で、OpenAI のキーは使えません（OpenAI のキーを渡すと 401 になります）。

```
AWS_BEARER_TOKEN_BEDROCK="<Bedrock API キー>"
BEDROCK_REGION=us-east-1
BEDROCK_ENDPOINT=runtime
```

エンドポイントが2種類あり、**できることと `MODEL` の書き方が違います**。

| `BEDROCK_ENDPOINT` | base_url | `MODEL` に書くもの | 用途 |
|---|---|---|---|
| `runtime`（推奨） | `https://bedrock-runtime.{region}.amazonaws.com/openai/v1` | 推論プロファイル（`us.openai.gpt-5.6-sol` / `global.openai.…`） | 通常のチャット。同期のみ |
| `mantle` | `https://bedrock-mantle.{region}.api.aws/v1` | モデルID（`openai.gpt-5.6-sol`） | **サーバーサイドツール（Web検索）**、GPT OSS の Responses、非同期 |
| `mantle-openai` | `https://bedrock-mantle.{region}.api.aws/openai/v1` | 同上 | mantle で `/openai/v1` 配下に提供されるモデル |

`runtime` では **MODEL に素のモデルIDを書くと通りません**（クロスリージョン推論プロファイル必須）。また `runtime` では **サーバーサイドツールが使えない**ため、Bedrock の Web検索は後述の Web検索エンジン側（mantle 固定）で使います。

エージェント JSON では `FUNC_NAME` に `generate_response_T_bedrock_openai` を指定します。`PARAMETER.endpoint` / `PARAMETER.region` で**エンジン単位にエンドポイントを上書き**できます（これらはリクエストボディには渡りません）:

```json
"GPT-Bedrock": {
  "NAME": "GPT-Bedrock",
  "FUNC_NAME": "generate_response_T_bedrock_openai",
  "MODEL": "us.openai.gpt-5.6-sol",
  "PARAMETER": {"endpoint": "runtime", "max_output_tokens": 20000},
  "TOKENIZER": "tiktoken",
  "MEMORY": {"limit": 10000, "role": "both", ...}
}
```

Bedrock の Responses API は既定で**リクエストと応答を30日間サーバー側に保持**します（`store: true`）。本システムは履歴を自前で持つため `store: false` を既定にしています。サーバー側の会話状態（`previous_response_id`）を使いたい場合のみ `PARAMETER.store` で上書きしてください。

**IMAGEGEN（画像生成）：**

```json
"IMAGEGEN": {
  "DEFAULT": "GPT-Image",
  "GPT-Image": {
    "NAME": "GPT-Image-1",
    "FUNC_NAME": "generate_image_dalle",
    "MODEL": "gpt-image-1",
    "PARAMETER": {"size": "1024x1024", "quality": "high"}
  },
  "nano-banana-2": {
    "NAME": "nano-banana-2",
    "FUNC_NAME": "generate_image_gemini",
    "MODEL": "gemini-3.1-flash-image-preview",
    "PARAMETER": {"aspect_ratio": "1:1"}
  },
  "GPT-Image-Azure": {
    "NAME": "GPT-Image-Azure",
    "FUNC_NAME": "generate_image_azure_dalle",
    "MODEL": "gpt-image-1",
    "PARAMETER": {"size": "1024x1024", "quality": "high"}
  }
}
```

| FUNC_NAME | 説明 |
|-----------|------|
| `generate_image_dalle` | OpenAI DALL-E による画像生成 |
| `generate_image_gemini` | Google Gemini による画像生成 |
| `generate_image_azure_dalle` | Azure OpenAI Service 上の dall-e/gpt-image デプロイ |
| `generate_image_grok` | xAI Grok Imagine による画像生成（`XAI_API_KEY`）。`PARAMETER` は `n`（1〜10）/ `aspect_ratio`（`1:1` `4:3` `16:9` `9:16` など）/ `resolution`（`1k` `1.5k` `2k`）/ `response_format`（`b64_json` `url`）。`size` は非対応（指定しても無視される） |
| `generate_image_openai_compatible` | OpenAI の Images API と同じ形で呼べる他社の画像生成（**Meta の Muse Image** など）。`BASE_URL` / `API_KEY_ENV` は LLM の `generate_response_T_openai_compatible` と同じ書き方。添付画像があると参照画像として編集（`images.edit`、Muse Image 2 は最大10枚）、無ければ生成。`PARAMETER` は `size`（`"1024x1024"` など）/ `n` / `output_format`（既定 `png`）。Muse Image 2 は `quality` を受け付けない。例：`"MODEL": "muse-image-2.0"`、`"BASE_URL": "https://api.meta.ai/v1"`、`"API_KEY_ENV": "META_MODEL_API_KEY"` |

**TTS（音声合成・回答の読み上げ）：**

回答を、答えたエージェント／ペルソナの声で読み上げます。音声は読み上げを頼んだときだけ作り、セッションフォルダの `speech/` に保存するので、同じ回答を2回目に再生するときは費用がかかりません（回答・声・エンジンのどれかが変わると作り直します）。

```json
"TTS": {
  "DEFAULT": "Gemini-TTS",
  "Gemini-TTS": {
    "NAME": "Gemini-TTS",
    "FUNC_NAME": "generate_speech_gemini",
    "MODEL": "gemini-3.8-flash-tts",
    "PARAMETER": {}
  }
}
```

| FUNC_NAME | 説明 |
|-----------|------|
| `generate_speech_gemini` | Gemini の TTS（`GEMINI_API_KEY`）。`MODEL` は `gemini-3.8-flash-tts` / `gemini-3.8-flash-lite-tts` など。声は `PERSONALITY.VOICE.VOICE_NAME`、無ければ `PARAMETER.voice_name`、それも無ければ `Kore` |

- **声は `PERSONALITY.VOICE` に書きます**（`"VOICE": {"VOICE_NAME": "Schedar"}`）。声の名前は提供元ごとに違うので、エンジンごとに変えるときは `"BY_ENGINE": {"<ENGINE.TTS のキー>": {"VOICE_NAME": "..."}}` で上書きします。
- **ペルソナの声は、そのペルソナの `personality`**（Notion / Excel / RDB の personality 列の JSON）に `VOICE` を書きます。`_apply_persona` と同じく、ペルソナの personality はエージェントの PERSONALITY を丸ごと置き換えるので、personality があって `VOICE` が無いペルソナはエンジンの既定の声になります（エージェントの声は引き継ぎません）。
- 読み上げるのは回答の本文だけです。参照の節・引用番号（`[1]`）・図やコード・URL・Markdown の記号は読みません。長い回答は文の切れ目で約400字ずつに分け、並列に作ってつなぎます（1,400字の回答で約3分半の音声）。
- 出力は WAV（24kHz・16bit・モノラル、1分あたり約2.9MB）です。
- `VOICE.STYLE`（話し方の指示）は Gemini には送りません。gemini-3.8-flash-tts はシステム指示を受け付けず、本文の前に書くと指示文まで読み上げることが多かったためです。指示を受け付けるエンジンを足すときのための項目です。
- 他社のエンジンを足すときは、`DigiM_FoundationModel.py` に `generate_speech_<提供元>(text, model, voice)` を書き、`(音声のバイト列, MIME タイプ)` を返します（WAV か 16bit PCM。PCM は MIME の `rate=` を読みます）。分割・結合・保存は `DigiM_Speech.py` が行います。
- **WebUI**：エージェントに `ENGINE.TTS` があり、答えたエージェント／ペルソナに声（`VOICE`、またはエンジンの `PARAMETER.voice_name`）が設定されているときだけ、回答の吹き出しの下に **Speak** ボタンが出ます。押すと音声を作ってその場で再生でき、画面を再読み込みするまでプレイヤーが残ります。
- **API**：`POST /sessions/{session_id}/turns/{seq}/speech`（保存済みの回答）と `POST /speech`（任意の文章）。どちらも WAV を返し、使ったエンジン・声・秒数を `X-Speech-*` ヘッダで返します（API リファレンス参照）。

#### THINKING（エージェント単位の Thinking Mode 既定値）

エージェント JSON トップレベルの任意ブロック。`Thinking Mode` / `Thinking Targets` / `Max Thinking Turns` のエージェント固有の推奨値を書けます。ユーザー数が増えたとき `users.json` の `Defaults` を毎回書き換えなくても、エージェント側に一元集約できます。

```json
"THINKING": {
    "MODE": true,
    "TARGETS": ["Habit", "RAG Query", "Books", "Skills"],
    "MAX_TURNS": 1
}
```

**優先順位**: `agent.THINKING.<field>` > ハードコード fallback（`Defaults` 側では Thinking は保持しません）。エージェント切替時 / セッション読み込み時に自動で再解決。

**Thinking Targets の候補フィルタ**（UI レンダリング時）:
- `Habit` / `RAG Query` / `Web Search`: 常に表示
- `Books`: `BOOK` があるときのみ
- `Skills`: `SKILL.TOOLS` / `SKILL.TOOL_LIST` が非空のときのみ
- `Personas`: `ORG` があるときのみ

**Skills ターゲット**: Thinking Agent が SKILL リストの `- name: description` を見て SKILL 名を配列で返します（`tools` キーは互換維持）。返された SKILL は、`SKILL.TOOLS[name].PHASE` に従って **BEFORE / CONTEXT / AFTER のいずれかで自動発火** します。`HABIT.TOOL_PICK` を経由する旧設計は廃止（下の SKILL 節を参照）。

**`web_search` フラグ vs `tools[]` の衝突対策**: Thinking Agent の判定に `web_search: true` と `tools: []` の二重路が存在するため、時事系クエリでは `web_search: true` が採用されて Tools 経路が発火しないことがあります。プロンプト側で「**検索が必要と判定した場合に限り**、ToolInfo に WebSearch 系 SKILL があるなら tools[] に入れて `web_search: false`」という**経路のルール**を明示 + コード側で条件が揃えば `tools=["WebSearch"]` に自動昇格します（`reasoning` に `[auto-promoted: ...]` 追記、Detail Information で確認可能）。ここを「必ず入れる」と書くと検索の要否判定ごと潰れ、全ターン検索になるので注意。検索不要と判定したときに WebSearch が候補から落ちた場合は、組込みフラグ経路（`execution.WEB_SEARCH`）も一緒に落とします — ここを残すと判定に関係なく検索が走ります。

#### EXECUTION_DEFAULTS（エージェント単位の実行既定値）

エージェント JSON トップレベルの任意ブロック。Conversation Settings のチェックボックスやセレクタの既定値を **エージェント側** で持てます。ユーザーの `Defaults` より優先されます。

```json
"EXECUTION_DEFAULTS": {
    "STREAM_MODE": true,
    "MEMORY_USE": true,
    "SAVE_DIGEST": true,
    "PRIVATE_MODE": true,
    "MAGIC_WORD_USE": true,
    "RAG_QUERY_GENE": true,
    "META_SEARCH": true,
    "WEB_SEARCH_GUARDRAIL": true,
    "WEB_SEARCH_ENGINE": "",
    "WEB_SEARCH_MAX_QUERIES": 4,
    "MAX_PERSONAS": 3,
    "PERSONAS_ALL": false,
    "PERSONAS_SELECTED": "ALL",
    "PERSONAS_MODE": "INDEPENDENT",
    "DISCUSSION_MAX_ROUNDS": 2,
    "DISCUSSION_MAX_TOKENS": 0,
    "DISCUSSION_MAX_REMARKS": 6,
    "DISCUSSION_SPEAKER_BIAS": 1.0,
    "TIME_MODE": "Real Date"
}
```

`PERSONAS_SELECTED` は、サイドバーの **Personas:** で最初に選ばれているペルソナです（`ORG` を持つエージェントだけ）。`"ALL"` で ORG の全員、`["R0002", "Vincent"]` のような配列で個別に指定します（`persona_id` か名前）。書かなければ誰も選ばれていません。エージェントか ORG を切り替えたときに入り、その後の手での変更はそのまま保たれます。`THINKING` の自動選定が ON なら、**選択中の人の中から**最大 `MAX_PERSONAS` 人が選ばれて答えます（下の「ORG / Persona」を参照）。`PERSONAS_ALL` を `true` にすると、自動選定をせず、選択中の全員が答えます（サイドバーの **Answer with all selected personas** の既定値）。`PERSONAS_MODE`（`INDEPENDENT` / `SEE_OTHERS` / `DISCUSSION` / `FREE_TALK`）と `DISCUSSION_MAX_ROUNDS` / `DISCUSSION_MAX_REMARKS` / `DISCUSSION_MAX_TOKENS` / `DISCUSSION_SPEAKER_BIAS` / `DISCUSSION_RULES` は、サイドバーの **Persona mode** とその設定の既定値です（下の「ペルソナの答え方」）。

`TIME_MODE` は Conversation Settings の **Time Setting** の既定値で、`"Real Date"`（実時刻）/ `"Custom Date"`（指定日時）/ `"No Date"`（日付を渡さない）のいずれか。`"Real Date"` を指定すると、セッションを開き直すたびに現在時刻が入り直します。

**優先順位**: `agent.EXECUTION_DEFAULTS.<field>` > `users.json Defaults.<field>` > ハードコード fallback。エージェント切替時 / セッション読み込み時に再解決。

ただし `TIME_MODE` だけは、そのセッションを実際に実行したときのモードがセッションに保存されているため、**保存されたモード > `EXECUTION_DEFAULTS.TIME_MODE` > 現在の選択** の順で解決されます（過去セッションを開いても、そのとき使っていた時刻設定が保たれます）。

省略されたフィールドはユーザー Defaults が生きます。「ユーザーの好み（言語 / speaking style / streaming ON/OFF 等）」は Defaults、「エージェントごとの推奨（RAG クエリ生成やメタ検索の ON/OFF 等）」は EXECUTION_DEFAULTS、という棲み分け。

> **SKILL になった項目はここに書きません。** Web Search / Reference Knowledge / Diagrams / Match input language は SKILL に移ったため、エージェント単位の既定値は `SKILL.TOOLS.<name>.DEFAULT` が持ちます。`WEB_SEARCH` / `CITE_KNOWLEDGE` / `DIAGRAM_MODE` / `EMPHASIS_MODE` は **EXECUTION_DEFAULTS から読まなくなりました**（同じ設定を2か所に書けると、SKILL 側が黙って勝つ形になるため）。`WEB_SEARCH_GUARDRAIL` / `WEB_SEARCH_ENGINE` / `WEB_SEARCH_MAX_QUERIES` は Skills の中に残っているウィジェットなので、ここに残ります（`WEB_SEARCH_MAX_QUERIES` は広い質問の検索本数の上限。「Web検索の設定」を参照）。

#### HABIT（振る舞いの切り替え）

ユーザーの入力に特定のトリガーワード（`MAGIC_WORD`）が含まれると、対応するプラクティス（処理パイプライン）に切り替わります。

```json
"HABIT": {
  "DEFAULT": {
    "MAGIC_WORD": [""],
    "PRACTICE": "practice_00Default.json"
  },
  "Chat": {
    "PURPOSE": "短く簡潔に応答してほしい／挨拶や軽い雑談などカジュアルなやり取り。",
    "MAGIC_WORD": ["簡潔に回答して", "簡潔に答えて"],
    "PRACTICE": "practice_01Chat.json"
  },
  "WRITING": {
    "PURPOSE": "記事・原稿を書いてほしいという依頼。アウトライン→初稿の2ターンで応じる。",
    "MAGIC_WORDS": ["記事を書いて", "原稿を書いて"],
    "PRACTICE": "practice_20Writing.json",
    "ADD_KNOWLEDGE": [
      {
        "RAG_NAME": "Tweets",
        "RETRIEVER": "Vector",
        "DATA": [{"DATA_TYPE": "DB", "DATA_NAME": "Sample04_Tweets"}],
        "TEXT_LIMITS": 1000,
        "DISTANCE_LOGIC": "Cosine"
      }
    ]
  }
}
```

- `MAGIC_WORD`: トリガーワードのリスト（空文字はデフォルト動作）
- `PRACTICE`: 実行するプラクティスファイル
- `KNOWLEDGE`: **HABITごとに固有のRAGデータソースを設定可能**。指定するとそのHABIT発動時のみ該当RAGを参照します
- `PURPOSE`（任意）: **Thinking Mode でのHABIT選択根拠**。Thinking Mode ON かつ Thinking Targets に `Habit` を含めているとき、Thinking Agent は各HABITの `PURPOSE`（この項目）を見て「この質問にこのHABITを使うか」を判定します。`PURPOSE` が無いHABITは `MAGIC_WORD` から推測されます。`DEFAULT` HABIT には基本的に不要（他に該当しなかったときのフォールバック）。Thinking Mode OFF の場合、`PURPOSE` は判定に使われません（MAGIC_WORD の一致だけで発動する従来動作）。

#### KNOWLEDGE（知識設定）

通常の対話で参照するRAGデータソースを定義します。

```json
"KNOWLEDGE": [
  {
    "NAME": "Experience",
    "RAG_DATA": [
      {"DATA_TYPE": "DB", "DATA_NAME": "Sample02_Experience"},
      {"DATA_TYPE": "DB", "DATA_NAME": "Sample03_Impressions"}
    ],
    "TEXT_LIMITS": 2000,
    "DISTANCE_LOGIC": "Cosine"
  }
]
```

- `RAG_DATA`: 参照するRAGデータソース（RAGマスターの `bucket` と対応）。複数指定可
- `TEXT_LIMITS`: コンテキストに含める最大文字数
- `DISTANCE_LOGIC`: 類似度計算方式（`Cosine`）

**`RETRIEVER: "Vector"` のエントリで参照されるキー**

| キー | 未指定時 | 用途 |
|---|---|---|
| `TIMESTAMP` | `CURRENT_DATE` 扱い | チャンクの日付の求め方。`CREATE_DATE`（データの `create_date`）/ `CURRENT_DATE` / 固定日付 |
| `TIMESTAMP_STYLE` | `%Y-%m-%d` | `{timestamp}` の表示書式（例 `%Y年%-m月%-d日`） |
| `CHUNK_TEMPLATE` | — | 1チャンクの整形。`{timestamp}` `{value_text}` 等を埋め込む |
| `LOG_TEMPLATE` | — | Detail Information / Analytics に出すログ行の書式 |
| `HEADER_TEMPLATE` | — | この RAG のコンテキスト冒頭に付ける見出し |
| `TEXT_LIMITS` | — | 上記のとおり |

未指定でもターンは失敗せず既定値で動きますが、エージェント読み込み時に **どの RAG エントリで何が欠けているか**を警告ログに出します。

```
WARNING [駒木乃英人] KNOWLEDGE.Experience is RETRIEVER=Vector but missing TIMESTAMP, TIMESTAMP_STYLE; defaults will be used
```

#### SKILL（補助能力・フェーズ制御ツール）

**TOOL と SKILL は別の概念です。**

- **TOOL** — 実行される処理そのもの。`user/common/tool/` のプラグインがレジストリに登録します。呼び出し元は **SKILL** か **HABIT（Practice）の1チェーン**のどちらかです
- **SKILL** — その TOOL を**1回の生成の中に組み込む枠**。`BEFORE` と `AFTER` の2つだけで、**独立した会話履歴にはなりません**

SKILL は **HABIT とは完全に独立した補助能力**です。HABIT 側から SKILL を呼ぶことはありません。

```json
"SKILL": {
    "TOOLS": {
        "WebSearch": {
            "PHASE": "BEFORE",
            "ACTIVE": true,
            "DEFAULT": true,
            "MERGE": "CONTEXT",
            "AS_REFERENCE": true,
            "ARGS_HINT": {}
        },
        "refine_expression": {
            "PHASE": "AFTER",
            "ACTIVE": true,
            "DEFAULT": true,
            "MERGE": "REPLACE"
        },
        "mood_score": {
            "PHASE": "AFTER",
            "ACTIVE": true,
            "DEFAULT": false,
            "MERGE": "APPEND",
            "HEADER": "## Mood Score",
            "ORDER": 10
        }
    }
}
```

| キー | 型 | 意味 |
|---|---|---|
| `PHASE` | `"BEFORE"` / `"AFTER"` | 生成の前か後か。旧 `"CONTEXT"` は `BEFORE` + `MERGE: "CONTEXT"` として読まれます |
| `ACTIVE` | bool | **使えるか**。`false` にすると選択肢に出ない（Temporary Override で一時的に戻せる） |
| `DEFAULT` | bool | **最初から選択済みにするか**。`ACTIVE` とは別物で、「使えるが既定はOFF」を書き分けられる。**キー自体を書かなければ**、フラグ型スキルは `users.json` の `Defaults` に従い、通常のツールはOFF（`EXECUTION_DEFAULTS` は参照しません）。**`DEFAULT` でONになっているだけの BEFORE スキルは「候補」**で、Thinking Mode が判定に関与するときは Thinking の選定に従います（下の起動パス参照）|
| `MERGE` | str | **ツールの出力をどこに入れるか**。下表参照。旧 `REWRITE: true` は `MERGE: "REPLACE"` として読まれます |
| `HEADER` | str | 組み込むときに付けるヘッダーのテンプレート。`{name}` が使えます。BEFORE/CONTEXT ではブロックの見出し、AFTER/APPEND では本文に付く見出し（例 `"## Mood Score"`）。未指定なら既定の見出し |
| `ORDER` | int | **組み込み／表示の順番**（昇順、既定 100、同値は宣言順）。BEFORE と AFTER で別々に効きます |
| `AS_REFERENCE` | bool | `MERGE: "CONTEXT"` 時のみ有効。true なら Detail Information の User query に SKILL 結果を露出 |
| `ARGS_HINT` | dict | ツール実行時に `add_info` として渡す固定引数（任意） |

**`MERGE` の値**

| PHASE | MERGE | 出力の行き先 |
|---|---|---|
| BEFORE | `CONTEXT`（既定） | 参照材料としてガードレール文でラップし、プロンプトに追加 |
| BEFORE | `PROMPT` | 指示文としてそのままプロンプトに追加 |
| BEFORE | `RECORD` | プロンプトには入れない（履歴操作など、副作用のために呼ぶツール） |
| AFTER | `REPLACE` | **結果が回答本文になる**（校正・引用注釈） |
| AFTER | `APPEND`（既定） | `HEADER` を付けて**回答の後ろに表示**。`response.text` には入れない |
| AFTER | `RECORD` | 記録のみ。回答は変えない |

> **`response.text` に入るのは `REPLACE` だけ**です。`APPEND` の出力は `response.skills` に保存して表示時に連結します。本文に混ぜると、感情スコアや翻訳が次のターンのメモリ・ダイジェスト・アナリティクスで「エージェント自身の発言」として扱われてしまうためです。
> BEFORE が注入したブロックも**会話履歴には残しません**（`prompt.query.text` からは除去し、`prompt.skills[<name>].wrapped` に全文を保持）。残すと次のターンで Web 検索結果がユーザーの発言として読み込まれます。

> 同梱エージェントは**全スキルに `DEFAULT` を明示**してあります。既定の挙動をエージェントファイルだけで読み切れるようにするためで、省略時フォールバックに依存している箇所はありません。

**フラグ型スキル（旧チェックボックス）**:

Conversation Settings に並んでいた出力系チェックボックスは、すべて SKILL.TOOLS のエントリになりました。これらは**レジストリのツールではなく**、選択すると対応する実行フラグが立つだけです（ツールとしては呼ばれず、`SKILL(<name>)` のターンも増えません）。定義は `DigiM_Agent.FLAG_SKILLS`。

| スキル名 | PHASE | 旧チェックボックス | 実行フラグ |
|---|---|---|---|
| `diagram_mode` | BEFORE | Diagrams | `DIAGRAM_MODE` |
| `emphasis_mode` | BEFORE | Emphasis | `EMPHASIS_MODE` |
| `match_input_language` | BEFORE | Match input language (Auto) | `PERSONALITY.LANGUAGE = "__AUTO__"` |
| `cite_knowledge` | AFTER | Reference Knowledge | `CITE_KNOWLEDGE` |

PHASE は「何に効くか」で決まっており（BEFORE＝リクエストを形作る / AFTER＝出来た回答に効く）、エージェント JSON 側の記述ではなく `FLAG_SKILLS` の値が使われます。LLM からは見えません（`TOOL_LIST` に出さないので Thinking Agent も選べません）— 呼べる関数が無いためです。手動選択と MAGIC_WORDS からは効きます。

**PHASE 定義**:
- **BEFORE**: HABIT の practice 実行前に走る。`MERGE` に従って結果をプロンプトへ組み込む（`CONTEXT` なら RAG クエリ生成とメイン LLM の両方に反映）。**独立した sub_seq は作らない**
- **AFTER**: HABIT の応答生成後に走り、**保存された回答本文**を入力として受け取る（引用注釈の後なので、画面に出ているものと一致します）。`## Reference Info` 以降・コードブロック・`[1]` の引用マーカーは `REPLACE` の対象から外して原文のまま戻します。**独立した sub_seq は作らない**

`REPLACE` が複数選ばれたときは、本文の切り出し・書き戻し・記録を**1回の後処理としてまとめて**実行します（途中の版は保存も表示もされません）。LLM 呼び出し自体は各ツールが自分のプロンプトを持つため1件ずつで、1回に束ねるには各 TOOL が指示文を外に出す契約が必要です（REPLACE ツールが2種類になった時点で設計します）。

**SKILL の起動パス（4 段構え、優先順・マージ実行）**:
- **1. Slash command**: `/<name> <query>` — SKILL 名がヒットしたら、そのエントリの PHASE で発火。`<query>` は HABIT の user_query として使われる（rest-of-line）
- **2. Skills ピッカー**: Conversation Settings の Thinking 設定の下に **`Skills (N)`** エクスパンダがあり、**BEFORE / AFTER の2つのマルチセレクト**（各列は `ORDER` 順）でそのターンに走らせる SKILL を選びます。Thinking Mode の ON/OFF に関係なく表示されます（フラグ型スキルはここでしか切り替えられないため）。Temporary Override で無効化した SKILL は出てきません。初期選択は各エントリの `DEFAULT` で決まります。自分でチェックしたものは「指示」として必ず実行され、`DEFAULT` でONになっているだけのものは「候補」扱いになります（下の 4 参照）
- **3. `SKILL.TOOLS[name].MAGIC_WORDS` マッチ**: ユーザーのクエリに magic word が含まれていれば無条件で発火（HABIT.MAGIC_WORDS と同じ発想。「そのスキルを呼ぶ自然表現」を書いておく）
- **4. Thinking Mode**: `Thinking Targets` に `Skills` を含めると Thinking Agent が SKILL の `description` を見て選定。このとき、**`DEFAULT` でONになっているだけの BEFORE スキルは Thinking が選んだときだけ実行されます**（既定ONのツールが毎ターン発火して判定が飾りになるのを防ぐため）。以下は候補にしません — ユーザーがピッカーで自分でチェックしたスキル、AFTER スキル（出力ポリシーであり、Thinking は「質問を解くために必要か」を聞かれているため）、フラグ型スキル（Thinking から見えない）。Thinking が判定を返せなかったときや `Thinking Targets` に `Skills` が入っていないときは、候補も従来どおり実行されます。マルチセレクトは Thinking Mode の ON/OFF に関係なく表示されます
- **同時使用可 & dedup**: 上記 4 経路が同じ SKILL を選んでも **1 回だけ実行**。順序は slash → 手動選択 → magic → thinking

**Web 検索の入口**: 旧 `WEB Search` チェックボックスは廃止され、**Skills の BEFORE で `WebSearch` を選ぶ**のが唯一の入口になりました（`execution.WEB_SEARCH` は選択から導出されます）。エンジン選択とガードレールは `WebSearch` 系を選んだとき、または Thinking Mode が ON のとき（Thinking が内部検索に使うため）だけ Skills の中に出ます。エンジン個別版（`WebSearch_Google` など）は自分でバックエンドを決めているので、エンジン選択は汎用 `WebSearch` のときだけ出ます。組込み経路と SKILL 経路が同じターンで二重に走らないための dedup はそのまま残っています（`prompt.web_search.skipped_reason` / `skipped_by` に記録）。API・スケジューラから渡す `execution.WEB_SEARCH` は従来どおり効きます。

**`agent_10Sample.json`** は**複製して新しいエージェントを作るためのテンプレート**なので、ユーザーが呼べるツール全部（19件）とフラグ型スキル4件を宣言済みです。コピーしたら不要なものを削るだけで済みます。主なものを抜粋:

| SKILL | PHASE | 用途 | MAGIC_WORDS |
|---|---|---|---|
| `WebSearch` | CONTEXT | 時事情報の Web 検索 | (Thinking / slash 経由) |
| `recall_similar_experience` | BEFORE | Vector KNOWLEDGE から自分の類似経験を思い出す | 「過去の似た経験を思い出してください。」「似た経験を振り返ってください。」 |
| `analyze_attachment` | BEFORE | 添付 CSV/TXT/MD の統計特徴を抽出 | 「添付データを分析してください。」「添付ファイルの特徴を分析してください。」 |
| `mood_score` | AFTER | ユーザーとアシスタントの Plutchik 8 感情スコア | 「感情スコアを表示してください。」「お互いの感情を分析してください。」 |
| `self_critique` | AFTER | 自分の応答に対する 3 軸のセルフクリティーク | 「自分の回答を批判的に検討してください。」「セルフクリティークしてください。」 |
| `translate_response` | AFTER | 応答を指定言語 (既定英語) に翻訳 | 「回答を英訳してください。」「回答を英語に翻訳してください。」 |
| `slide_deck_prompt` | AFTER | 応答を PowerPoint 化するときの構成を、**スライド生成 AI (Gamma/Beautiful.AI/Canva Magic Studio/PowerPoint Copilot) 向けの投入プロンプト**として作成 | 「スライド構成を作成してください。」「プレゼン資料の構成を作成してください。」 |

いずれも「常時発火」ではなく、**上記トリガーが揃った時だけ選定される**設計。tool の `description` に `Use ONLY when...` を明記しているため、Thinking Agent もむやみに拾いません。


**MAGIC_WORDS は明示的な命令文で書く**: 「英訳して」「パワポで」のような断片は通常の会話でも現れるため、SKILL が乱発します。HABIT の `エシカルチェックしてください。` `川柳を詠んでください。` と同じく、**「〜してください。」まで含んだ文**にして誤発火を防ぎます。曖昧な発火は Thinking Mode に任せる方が安全です。
**旧設計の廃止**: `HABIT.TOOL_PICK` エントリと `practice_55ToolPick.json` は不要になりました。既存エージェント JSON から `HABIT.TOOL_PICK` は削除済み。旧 `SKILL.TOOL_LIST` + `INACTIVE_TOOLS` シェイプも自動変換されて動作（全て `BEFORE` + `MERGE: "CONTEXT"` として import）。

#### 統計検索（`StatsSearch`）とペルソナ別の SKILL

**`StatsSearch`** は、統計の数値が要る質問のときだけ外部を検索する BEFORE の SKILL です（`user/common/tool/stats_search.py`）。どのエージェントでも使えます。

1. 小さなサポートエージェント（`agent_51StatsSearch.json`。エージェントの `SUPPORT_AGENT.STATS_SEARCH` で差し替え可）が、質問に人口・面積・距離・資源・エネルギー・食料・水・気候・災害・経済などの数値が役立つかを判定する。要らなければ何も足さない（判定の1回だけ）
2. 要るときは、調べる統計を最大3件（`ARGS_HINT.max_queries` で変更可）の依頼文にし、Web 検索エンジン（`ARGS_HINT.engine`、無ければ `WEB_SEARCH_DEFAULT`）で並列に検索する。依頼文は、公的統計・国際機関（総務省統計局・e-Stat、国土地理院、気象庁、国連、世界銀行、OECD、IMF、IEA、FAO、WHO、IPCC など）の数値を、単位・年次・出典つきで求める
3. 結果は出典つきの参考資料として、回答の前に入る（`MERGE: CONTEXT`）

エージェント全体で使うなら、`SKILL.TOOLS` に `"StatsSearch": {"PHASE": "BEFORE", "MERGE": "CONTEXT", "AS_REFERENCE": true}` を書きます。

**ペルソナ別の SKILL**: ペルソナの `skills` 列（Notion なら `skills` プロパティ）に SKILL 名をカンマ区切りで書くと、**そのペルソナが答えるときだけ**その SKILL が走ります。`-WebSearch` のように頭に `-` を付けると、ターンで走った SKILL の結果をそのペルソナの入力からだけ外します。

- ターンの BEFORE の SKILL は、ペルソナに分かれる前に親エージェントで1回走る。ペルソナの SKILL は、そのあと各ペルソナの実行の中で、そのペルソナの質問に対して走る（入力はユーザーの質問だけ）
- 設定（PHASE / MERGE / HEADER / ARGS_HINT）は、エージェントの `SKILL.TOOLS` にあればそれを使い、無ければ BEFORE・CONTEXT として扱う。AFTER の SKILL はペルソナ別にできない
- 記録はそのペルソナの回答の `prompt.skills` に残る（`persona` にペルソナ名）。ほかのペルソナの記録は変わらない
- The Round では、Domon の `skills` に `StatsSearch` を設定している（量や規模の話のときだけ統計を引く）

**永続化 & 表示**:
- BEFORE SKILL 結果: `prompt.skills` に `{name: {phase, merge, order, header, as_reference, raw, wrapped, input, export_contents, model, prompt_token, response_token}}` として保存。Detail Information の User query セクションにブロックで露出
- AFTER SKILL 結果: `response.skills` に同形で保存（`APPEND` は `text`、`REPLACE` は `chars_in` / `chars_out` / `applied`）。`REPLACE` が本文を書き換えたことは `response.rewrites` にも残ります
- SKILL が自分で呼んだ LLM のトークンは `prompt_token` / `response_token` に記録され、Detail Information に **Skill tokens** と **Turn total tokens** として出ます（`prompt.token` / `response.token` はメモリ予算に使われるため据え置き）
- **チャット画面のユーザーバブル**: `_strip_skill_wraps()` で reference material の wrap を削除して表示（可読性優先）。**chat_memory の `prompt.query.input` / `text` には wrap 付きのまま保存**されるので、次ターンの memory retrieval / digest では引き続き SKILL 内容が参照可能
- **URL / 引用**: `MERGE: "CONTEXT"` の BEFORE SKILL が 4-tuple の 4 番目に URL リスト (`export_contents`) を返した場合、`DigiMatsuExecute` が **自動的に `web_search_log["urls"]` にマージ** → 既存の `citation_inject` が web 引用として処理し、応答本文末尾に `## References` セクション + 本文中 `[N]` マーカーを付与。built-in Web Search と完全に同じ経路
- BEFORE / AFTER SKILL 結果: chat_memory の別 sub_seq として `role="skill"`, `setting.agent_name="SKILL(<name>)"` で保存

**`MERGE: "CONTEXT"` の Reference material ラッピング**: LLM がツール結果を「口調はペルソナで、固有名詞・数字・日付は忠実に、段落丸ごとコピーは NG、`[1][2]` マーカーは引用に活用可」で扱うよう指示する guardrail 文言でラップされます。Web検索（`WebSearch` 系と built-in Web Search）だけは専用の文言を使います（「Web検索の設定」を参照）。

**Thinking Targets の `Skills` オプション露出条件**: 新 `SKILL.TOOLS` (dict) または旧 `SKILL.TOOL_LIST` (list) の**どちらか一方でも非空**なら multiselect に自動追加（旧称 `Tools` の JSON も読み込み時に `Skills` へ正規化）。`THINKING_TARGETS.tools` フラグの既定値は他フラグと同様 `True`（キー欠落時は tool 経路を honor する保守的 default）。

#### FEEDBACK（フィードバック設定）

回答へのコメントの保存先（CSV / Notion）と、記録する列を決めます。書き方と、記録される項目（ユーザー名・サービスID・ユーザーID・エージェント・ペルソナ名など）は、「Chat タブのその他の機能」章の [フィードバック](#フィードバック回答への評価コメントの記録) で説明しています。

#### SUPPORT_AGENT（補助エージェント）

メインの対話をサポートする補助エージェントを指定します。各補助エージェントは独立したエージェントJSONとして定義されており、カスタマイズ可能です。

```json
"SUPPORT_AGENT": {
  "DIALOG_DIGEST": "agent_60DialogDigest.json",
  "ART_CRITICS": "agent_24ArtCritic.json",
  "EXTRACT_DATE": "agent_54ExtractDate.json",
  "RAG_QUERY_GENERATOR": "agent_5AQGenUserIntent.json",
  "THINKING": "agent_50Thinking.json",
  "KNOWLEDGE_INTERPRET": "agent_57KnowledgeInterpret.json"
}
```

| エージェント名 | 役割 |
|------|------|
| `DIALOG_DIGEST` | 会話履歴のダイジェスト（要約）を生成 |
| `ART_CRITICS` | 画像生成後の解説・批評を生成 |
| `EXTRACT_DATE` | ユーザー入力から日付情報を抽出（RAGのメタデータ検索に使用）。**汎用の `META_EXTRACT` が登録されていない場合の後方互換パス** |
| `META_EXTRACT` | 汎用メタ抽出（`DATE` / `CATEGORY` / `NUMBER` / `TEXT` を 1 コールで抽出）。登録すると `EXTRACT_DATE` より優先されます。`META_SEARCH.CONDITIONS[]` の `EXTRACTOR` キーごとに値を返す JSON を生成 |
| `RAG_QUERY_GENERATOR` | ユーザー入力からRAG検索用の補助クエリを生成。**単一の文字列・配列のほか、固定／ランダムと呼び出し数をまとめたセクション形式で指定可**（下記「複数 RAG クエリジェネレータ」参照） |
| `THINKING` | ユーザーの質問を分析し、Habit選択・Web検索・RAGクエリ生成・Book追加・**Tool呼び出し** を動的に判定（Thinking Mode有効時）。Thinking Targets に `Skills` を含めているとき、Thinking Agent は SKILL 一覧の名前 + description を見て「この質問にどの tool を呼ぶか」を判定し、選ばれた場合は自動で HABIT を `TOOL_PICK` に切り替えて engine-agnostic dispatcher に narrow 済み tool リストを渡す（`in_execution["_THINKING_TOOL_LIST"]` 経由）。**マルチターン対応**: `Max Thinking Turns > 1` にすると、各ターンの Thinking JSON の `sufficient=false` を検知して**予備 Web 検索**を実行 → 結果を次ターンの Thinking プロンプトに渡す B型ループ が動作。`sufficient=true` か上限到達で break。予備検索は `_WEB_SEARCH_CACHE` 経由でメイン応答パスに流用（二重発火なし）。<br>**プロンプトテンプレの placeholder**: `PROMPT_TEMPLATE.Thinking Agent` は `{PreviousThinking}` (前ターンの判定 JSON) と `{WebSearchPreview}` (予備検索結果テキスト) を含み、[user/common/tool/thinking.py](user/common/tool/thinking.py) が実行時に `.replace()` で差し込みます。カスタマイズする際はこの2つの placeholder を残してください（削除すると 2ターン目以降が前情報無しで走ることになります）。出力 JSON にも `sufficient` フィールドを含めることが必須 |
| `KNOWLEDGE_INTERPRET` | Analytics Results - Knowledge Utility の「LLM解釈」ボタンが押されたときに、CSV/類似度ランク（+任意で散布図画像）を読んで「全体構成と今回の選択傾向」「貢献度分析（回答距離−質問距離）」「注目点・改善示唆」を返す（バックデータ中心・Vision任意） |
| `CITATION_INJECT` | 本回答生成後、Web検索URLとBOOKチャンクを引用ソースとして `[N]` マーカーを本文末文に挿入し、末尾に `## References` セクションを付与する。Web検索URL or BOOKチャンクのどちらかが使われていれば自動発火（KNOWLEDGE は対象外）。デフォルトは Claude-Haiku-4.5 等の軽量モデル。LLM失敗時は本文不変で References のみ追加するフォールバックあり。**LLM出力に `[N]` マーカーも `## References` も含まれない場合は「対応関係なし」とみなして元の本文をそのまま維持**（LLMが弁解文を返しても元回答が守られる） |
| `REFINE_EXPRESSION` | 回答の日本語表現だけを直す校正パス。`refine_expression` SKILL（PHASE=AFTER）から呼ばれ、(1) 実際には言わない表現、(2) 英語の直訳のような大げさな表現、(3) 文の繋がりがおかしいところ の3点だけを直す。事実・主張・口調・段落構成は変えず、直した本文だけを返す。直す基準は `PROMPT_TEMPLATE."Refine Expression"` に **T1〜T7 の7パターン**として置いてあり（指示語の指す先が無い／日本語として言わない言い回し／主語述語の不一致／事実への不要な枠／自明な宣言／対象とずれた強い語／前文と繋がっていない）、新しい癖が見つかったらプロンプト側に足すだけでよい。LLM には**まず該当箇所を列挙させ、そのあとに直した本文を出させる**形式（`<<<CHECK>>>` / `<<<FIXED>>>`）で、ツール側はマーカー以降だけを返す。列挙させると検出数が大きく増えるため（例の列挙だけのプロンプトでは4件→16件）、列挙結果は `logger.info` に残して出力には含めない。LLM失敗時・出力が元の7割未満のときは元の本文をそのまま返す（校正パスが回答を失わないため）。`REWRITE: true` で登録されており、**結果は回答本文を置き換える**（別ターンを作らない）。入力は保存された最終本文なので引用注釈の後であり、`## Reference Info` 以降と ``` で囲まれたブロック、`[1]` のような引用マーカーは校正対象から外して原文のまま戻す。書き換えた事実と元の文字数は `response.rewrites` に残り、Detail タブに出る |

##### サポートエージェントへのメインエージェント継承（`INHERIT`）

`SUPPORT_AGENT` の各エントリは**文字列（従来どおり）**に加えて **dict 形式**が書けます。dict にすると、**メインエージェントの PERSONALITY の一部**と、**指定した KNOWLEDGE / BOOK**をそのサポートエージェントに引き継げます。

```json
"SUPPORT_AGENT": {
    "THINKING": {
        "AGENT_FILE": "agent_50Thinking.json",
        "INHERIT": {
            "PERSONALITY": ["CHARACTER", "SPEAKING_STYLE"],
            "KNOWLEDGE": ["Identity", "Style"],
            "BOOK": ["History"]
        }
    },
    "RAG_QUERY_GENERATOR": {
        "FIXED": [
            {"AGENT_FILE": "agent_5AQGenUserIntent.json",
             "INHERIT": {"PERSONALITY": ["CHARACTER"], "KNOWLEDGE": ["Identity"]}}
        ],
        "RANDOM": {
            "MAX_CALLS": 1,
            "AGENTS": ["agent_5BQGenGeneralKeywords.json", "agent_5CQGenAgentInterest.json"]
        }
    },
    "DIALOG_DIGEST": "agent_60DialogDigest.json"
}
```

| キー | 値 | 意味 |
|---|---|---|
| `AGENT_FILE` | str | 呼び出すサポートエージェント |
| `INHERIT.PERSONALITY` | フィールド名の配列 / `true` | メインの PERSONALITY から指定フィールドを**上書きコピー**。`true` で全フィールド |
| `INHERIT.KNOWLEDGE` | `RAG_NAME` の配列 / `true` | メインの KNOWLEDGE から該当エントリを**追加**（サポート側が元々持つものは消さない） |
| `INHERIT.BOOK` | `RAG_NAME` の配列 / `true` | 同上（BOOK） |

**KNOWLEDGE / BOOK は「追加」であって上書きではありません。** サポートエージェント自身が宣言しているエントリはそのまま残り、`RAG_NAME` が重複するものはスキップされます。PERSONALITY だけは指定フィールドを上書きします（ペルソナ実行時はペルソナが優先）。

**KNOWLEDGE / BOOK を引き継ぐときは、メインの `DEFINE_CODE` も一緒に引き継ぎます。** 引き継いだエントリの `FILTER`（`DEFINE_CODE`）や Graph の `SELF_FROM_DEFINE_CODE` が、メイン（ペルソナ実行ならそのペルソナ）と同じ人を指すためです。引き継がないと、サポートエージェント自身の `DEFINE_CODE` で絞ることになり、ペルソナごとの知識が全員分の検索になったり（Vector）、誰の行も選ばれなかったり（Graph の `SCOPE_TO_SELF`）します。たとえば The Round のメンバーが動くときは、引き継いだ `Value` がそのメンバーのグラフに絞られます。

**何のためか**: 従来は「メインの人格・知識を使わせたい」ために、汎用サポートエージェントを丸ごとコピーした派生（`7X` / `8X` 帯）を手で維持していました。`INHERIT` を使えば **汎用エージェントを直接指定したまま、必要な人格フィールドと知識だけを借りられる**ので、派生ファイルを増やさずに済みます。

**実装メモ**: 解決結果は `DigiM_Agent.SupportAgentRef`（`str` のサブクラス）として渡されます。ファイル名として振る舞うので、ログ出力・`json.dumps`・`os.path.exists`・名前比較といった既存の扱いはそのまま動き、継承情報だけが付随します。文字列エントリのときは `str` のままなので**既存エージェントは完全に無影響**です。

**サポートエージェントの Date 参照**: `THINKING` / `RAG_QUERY_GENERATOR` / `EXTRACT_DATE` などのサポートエージェントは、親エージェント（メインチャット）の Date 設定（Real Date / Custom Date）をそのまま引き継ぎます。ただし親が **No Date** モードのときは、サポートエージェントだけは**現在の実時刻に自動フォールバック**します（「最近」「今の」等の相対表現や `EXTRACT_DATE` の日付範囲解決を成立させるため）。メインの応答（ユーザー向け）は No Date のままなので、ロールプレイやペルソナ設定は壊れません。

**Thinking Mode と Web検索エンジンの関係**: Thinking Agent は原則としてエンジンを指定せず、`setting.yaml` の `WEB_SEARCH_DEFAULT` を尊重します（特定エンジンを推す明確な理由がある場合のみ Thinking が上書き）。ユーザーが WebUI で Web Search を明示的にONにしている場合、Thinking はそれを弱めることはなく、必要に応じてエンジン推奨を追加するだけです。

##### 複数 RAG クエリジェネレータ（クエリのバリエーション × メタ検索）

`RAG_QUERY_GENERATOR` に複数のジェネレータを登録すると、それぞれが**異なる切り口の検索クエリを 1 本ずつ生成**し、各クエリが独立した `QUERY_SEQ` としてベクトル検索に投入されます。クエリのバリエーションを増やすことで、[META_SEARCH](#meta_search汎用メタ検索期間--カテゴリ--数値--部分一致でボーナス) の絞り込みと組み合わせたときのベクトル検索の柔軟性・網羅性が上がります。

```json
"SUPPORT_AGENT": {
    "RAG_QUERY_GENERATOR": {
        "FIXED": [
            "agent_5AQGenUserIntent.json"
        ],
        "RANDOM": {
            "MAX_CALLS": 2,
            "AGENTS": [
                "agent_5BQGenGeneralKeywords.json",
                {"AGENT_FILE": "agent_5CQGenAgentInterest.json",
                 "INHERIT": {"PERSONALITY": ["CHARACTER"]}},
                {"AGENT_FILE": "agent_5DQGenExample.json", "ACTIVE": false}
            ]
        }
    }
}
```

| キー | 意味 |
|---|---|
| `FIXED` | 毎ターン必ず呼ぶジェネレータ。**`MAX_CALLS` の数には含めない** |
| `RANDOM.MAX_CALLS` | `RANDOM.AGENTS` から 1 ターンに呼ぶ数（**既定 `2`**、`0` で固定だけ）。上の例では固定 1 本＋ランダム 2 本＝3 本 |
| `RANDOM.AGENTS` | `MAX_CALLS` の数まで選んで呼ぶジェネレータ（選び方は下記） |

`FIXED` / `RANDOM.AGENTS` の各エントリは、ファイル名の文字列か、次のキーを持つ dict です。

| キー | 意味 |
|---|---|
| `AGENT_FILE` | ジェネレータのエージェントファイル |
| `INHERIT` | メインエージェントの PERSONALITY・KNOWLEDGE・BOOK を引き継ぐ（[INHERIT](#サポートエージェントへのメインエージェント継承inherit) と同じ書き方） |
| `ACTIVE` | `false` で呼ばない（エントリを消さずに外せる）。省略時は `true` |
| `ADD_TO_CONTEXT` | `true` で、そのジェネレータの出力を**メインエージェントの知識としてコンテキストに組み込む**（下記）。省略時は `false`（検索クエリにだけ使う） |
| `RAG_NAME` | 組み込むときの知識の名前（Detail Information・Knowledge Utility に出る）。省略時はジェネレータの `NAME` |
| `HEADER_TEMPLATE` | 組み込むブロックの先頭に付ける文。省略時は無し |
| `CHUNK_TEMPLATE` | 出力の差し込み方。`{rag_name}` `{agent_name}` `{agent_file}` `{query}` `{response}` `{response_tokens}` が使える。省略時は `"[{rag_name} / {agent_name}]\nQ: {query}\nA: {response}\n\n"`（AgentSearch と同じ） |
| `LOG_TEMPLATE` | Detail Information の [RAG context] に出す1行。省略時は AgentSearch と同じ |
| `TEXT_LIMITS` | 組み込むブロック（ヘッダーを含む）の文字数の上限。超えた分は切り捨てる。省略時は `2000` |

従来の書き方（単一文字列・配列・dict 1つ）もそのまま動き、全部 `RANDOM` として扱います。このときの呼び出し数はトップレベルの `RAG_QUERY_GENERATOR_MAX_CALLS`（既定 `2`）です。セクション形式では `RANDOM.MAX_CALLS` を使い、トップレベルの値は無視します（Agent Maintenance が警告します）。`RANDOM` を配列にして、`MAX_CALLS` をセクションの直下に書いた形も読めます（意味は同じ）。

**選定ロジック**（`RANDOM` の選び方。優先順）:
1. **Thinking Mode** — Thinking Targets に `RAG Query` を含めると、Thinking Agent が `RANDOM` の各ジェネレータの `PURPOSE` を読んで**質問に合う組合せ**を `rag_query_generators` として返す（`MAX_CALLS` まで）。「似た切り口ばかり選ばず補完的な視点を選べ」とプロンプトで指示済み。`FIXED` は選ぶまでもなく呼ぶので、Thinking には見せない
2. **フォールバック（Thinking 未使用時）** — `RANDOM` から**ランダムに `MAX_CALLS` 個をサンプリング**。毎回 JSON の先頭 N 個に固定されず、ターンを重ねるうちに登録した切り口を一巡するので、同じ質問でも違う角度の知識が拾えます

どちらで選ばれたかは Detail Information のログ (`selection_mode`: `thinking` / `random`。`RANDOM` を呼ばなかったときは `fixed`) で確認できます。固定で呼んだジェネレータには `(fixed)` が付きます。

**出力をコンテキストに組み込む（`ADD_TO_CONTEXT`）**: `true` のジェネレータは、出力が検索クエリに使われるのに加えて、AgentSearch の結果と同じ形で**メインエージェントのコンテキストに知識として入ります**（KNOWLEDGE の後ろ）。たとえば「質問から事実側のキーワードを挙げる」ジェネレータの出力を、回答で押さえるべき観点としてそのまま渡せます。組み込んだ出力は参照としても記録されるので、Detail Information の [RAG context]・Knowledge Utility・Reference Knowledge に1件の知識として出ます（Detail の [RAG search query] にも `Added to context as: <RAG_NAME>` と出ます）。組み込むのは**そのターンで呼ばれたジェネレータだけ**で、`RANDOM` に入れたものは選ばれたターンにだけ入ります。

**実行**: 選ばれたジェネレータは `ThreadPoolExecutor` で**並列実行**され、全応答をまとめて 1 回の `embed_texts_batch` でベクトル化します（逐次より高速）。1 つが失敗しても他は生き残り、警告ログのみ残します。

**ジェネレータ側の `PURPOSE`**: 各ジェネレータのエージェント JSON トップレベルに `PURPOSE` を書くと、それが Thinking の判断材料になります（`PURPOSE` → `ACT` → `DISPLAY_NAME` のフォールバック順。HABIT / BOOK と同じパターン）。

**同梱ジェネレータ**:

| エージェント | 切り口 |
|---|---|
| `agent_5AQGenUserIntent.json` | 背景・動機・深層心理から掘り下げる（汎用） |
| `agent_5BQGenGeneralKeywords.json` | 固有名詞・専門用語・同義語・時期/数値条件など**事実側の検索語**を抽出（心理系と組むと網羅性が上がる） |
| `agent_5CQGenAgentInterest.json` | エージェント自身の視点・専門性・こだわりから関心を持つキーワードを挙げる（その人格ならではの切り口。`INHERIT` でメインの KNOWLEDGE を渡すと効く） |

**可視化**: Knowledge Utility / APE の散布図では `QUERY_SEQ` ごとに色分けされます。`0` = 元の質問（deepskyblue）、`1` = 質問＋会話履歴（blue）、**`2` 以降 = 生成されたクエリのバリエーション（紫系）**。ジェネレータが複数のときは `purple` → `darkviolet` → `mediumorchid` → `indigo` と紫の色相をローテーションするので、どのジェネレータ由来のヒットかを判別できます。

**クエリ自体の位置マーキング**: Analytics Results の散布図には、チャンクだけでなく **各クエリ自身の位置**が番号付きの★マーカーで重ねて描かれます。マーカーの色はチャンクと同じ `QUERY_SEQ` 配色なので、「このクエリの周辺にどのチャンクが集まっているか」を一目で確認できます。

- **投影方法**: PCA はチャンクで学習した空間にクエリを `transform()` で射影。t-SNE は out-of-sample transform が無いため、チャンク＋クエリをまとめて fit してから分離（チャンク座標がわずかに変わります）
- **凡例**: グラフの**外側（右）**に配置されるのでプロット領域を隠しません。`[番号] 種別: クエリ先頭20文字` の形式で、タイトルに総数 `Queries (N)` を表示。番号は★マーカーの中にも白抜きで描かれるので、凡例と突き合わせなくても識別できます
- **種別**: `input`（元の入力）/ `input+history`（会話履歴・状況を連結したもの。digest や situation がある場合のみ）/ `intent`（RAG クエリジェネレータの出力、選択された個数分）
- **保存データ**: クエリベクトルはセッションの `vec/<seq>-<sub_seq>_queries.npy` に、20文字プレビューと種別は `prompt.query.query_labels` に保存されます。この対応が入る前のターンではマーカーは描かれません（後方互換）
- **日本語表示**: 凡例に日本語が入るため、matplotlib のフォントは `IPAexGothic` / `Noto Sans CJK JP` など**インストール済みの CJK フォントを自動選択**します（無ければ DejaVu Sans にフォールバック）

**トークン内訳**: Detail Information の Token Usage タブでは、ジェネレータごとに `RAG Query Gen #1` / `#2` … と行が分かれて表示されます。

#### BOOK（参考情報）

エージェントが「知っている本や名言」としてRAGデータから情報を取得し、WebUIの Book セクションに表示します。

```json
"BOOK": [
  {
    "RAG_NAME": "Quote",
    "PURPOSE": "会話の中で著名人の名言を引きたい／格言や含蓄のある一言で締めくくりたいときに参照する。",
    "DATA": [{"DATA_TYPE": "DB", "DATA_NAME": "Sample10_Articles"}],
    "HEADER_TEMPLATE": "以下はあなたが気に入っている著名人による名言です。\n",
    "CHUNK_TEMPLATE": "・{speaker}「{value_text}」\n\n",
    "TEXT_LIMITS": 1000,
    "DISTANCE_LOGIC": "Cosine"
  }
]
```

`HEADER_TEMPLATE` と `CHUNK_TEMPLATE` でRAGデータの表示フォーマットをカスタマイズできます。`{フィールド名}` でRAGデータの値を埋め込めます。

**PURPOSE（Thinking Mode でのBook選択根拠）**: Thinking Mode ON かつ Thinking Targets に `Books` を含めているとき、Thinking Agent は各BOOKの `RAG_NAME` と `PURPOSE`（この項目）を見て「この質問にこのBookを使うか」を判定します。`PURPOSE` を書いていないBOOKは `RAG_NAME` からの推測になるため、意図した通りに選ばれないことがあります。`Thinking Mode OFF` の場合、`PURPOSE` は判定に使われません（BOOKはUIで選択したものがそのまま使われる従来動作）。

**PageIndex型 BOOK（ページインデックス検索）：**

ベクトル検索ではなく、LLMがページインデックスから関連ページを選択してコンテキストに注入する方式です。構造化されたドキュメント（システムガイド等）に向いています。

```json
"BOOK": [
  {
    "RAG_NAME": "SystemGuide",
    "RETRIEVER": "PageIndex",
    "DATA": [
      {
        "DATA_TYPE": "PAGE_INDEX",
        "DATA_NAME": "DigiMPGSystemGuide",
        "SUPPORT_AGENT": "agent_55PageIndexSearch.json"
      }
    ],
    "HEADER_TEMPLATE": "【システムガイド】以下はシステムに関する技術情報です。\n",
    "LOG_TEMPLATE": "'rag':'{rag_name}', 'page_id':'{page_id}', 'title':'{title}', 'category':'{category}', 'summary':'{summary}'",
    "TEXT_LIMITS": 6000,
    "MAX_PAGES": 5,
    "DISTANCE_LOGIC": "PageIndex"
  }
]
```

| 項目 | 説明 |
|------|------|
| `RETRIEVER` | `PageIndex` を指定 |
| `DATA_TYPE` | `PAGE_INDEX` を指定 |
| `DATA_NAME` | `user/common/rag/pages/` 配下のフォルダ名 |
| `SUPPORT_AGENT` | ページ選択に使うLLMエージェント |
| `LOG_TEMPLATE` | Detail Informationに表示するログ形式。`{rag_name}`, `{page_id}`, `{title}`, `{category}`, `{summary}` が使用可能 |
| `MAX_PAGES` | 1クエリで選択する最大ページ数 |

ページデータは `user/common/rag/pages/{DATA_NAME}/` 配下に `_index.json`（ページ一覧）と各ページの `.md` ファイルを配置します。Notion連携で `rags.json` に `"data_type": "pageindex"` を定義すると、「Update RAG Data」で自動生成されます（詳細は「ページインデックスRAG（pageindex型）」の項を参照）。

**位置パンくず（自動付与）**: PageIndex で選択された各ページの本文先頭に、ID階層から逆引きした `[Path] 親タイトル > 子タイトル > 自タイトル` という1行が自動的に差し込まれます（例：`id=1-1-1` → `[Path] システム概要 > アーキテクチャ > ChromaDB連携`）。これにより LLM がページの **知識全体における位置づけ** を把握できます。中間IDが `_index.json` に存在しない場合はそのセグメントを黙ってスキップ。

<a id="graph型-knowledge--bookgraphrag検索"></a>
**Graph型 KNOWLEDGE / BOOK（GraphRAG検索）：**

エンティティ（実体）と述語付きエッジだけを持つ**純構造の知識グラフ**から、クエリに関わる**経路（シードエンティティ間のつながり）と近傍**を取得してコンテキストに注入します。チャンク本文はグラフに持たず、本文知識は従来どおり Vector RAG（ChromaDB）を**併置**して担当させる役割分離の設計です。ノード・エッジには `props`（状態: 生年月日/居住地、役職/期間など）を持てます。

```json
"KNOWLEDGE": [
  {
    "RAG_NAME": "GovernanceGraph",
    "RETRIEVER": "Graph",
    "DATA": [ { "DATA_TYPE": "GRAPH", "DATA_NAME": "sample_governance" } ],
    "HOPS": 2,
    "EDGE_LIMIT": 30,
    "FANOUT_LIMIT": 5,
    "DOMAIN_BONUS": 1.3,
    "PROPS_LIMIT": 5
  }
]
```

| 項目 | 説明 |
|------|------|
| `RETRIEVER` | `Graph` を指定 |
| `DATA_NAME` | rags マスタの `data_type: "graph"` エントリ名（`file_path` でグラフフォルダに解決）。未登録なら `user/common/rag/graph/{DATA_NAME}/` |
| `HOPS` | シードからの近傍展開の深さ（既定2） |
| `EDGE_LIMIT` | コンテキストに入れるエッジ総数の上限（既定30）。経路エッジは保護枠として最優先 |
| `FANOUT_LIMIT` | 1ノードあたりの展開エッジ上限＝ハブの枝刈り（既定5） |
| `DOMAIN_BONUS` | クエリがドメイン名（例:「海外動向」）を含むとき、一致ドメインのエッジに掛けるスコア倍率（既定1.3） |
| `PROPS_LIMIT` | シードノードの状態（props）をコンテキストに出す最大件数（既定5） |
| `SELF_NODES` | 話し手自身を表すノード名のリスト。回答はペルソナの一人称（私）で書かれて自分の名前が出ないため、Knowledge Utility の関係ごとの判定ではこれらを常に「回答に出ている」とみなす。未指定ならエージェントの `NAME` / `DISPLAY_NAME` |
| `SELF_FROM_DEFINE_CODE` | 話し手のノード名を `DEFINE_CODE` から取るときのキー名（例: `"USER_NAME"`）。1つのエージェントが複数のペルソナとして答える（ペルソナが `DEFINE_CODE` を差し替える）ときに使う。取れた名前は質問に出ていなくてもシードになり、`SELF_NODES` にも加わる |
| `SCOPE_TO_SELF` | `true` で、話し手の辺と同じ取り込み元の行（Notion のページ）から作られた辺と状態だけを使う。概念ノードを複数のペルソナで共有しているグラフで、他のペルソナの価値観が混ざらないようにする。話し手が決まらないときは何も返さない |

コンテキストは `■経路`（向き付きチェーン）・`■関係`（述語の括弧内に props をインライン表示）・`■主要エンティティの状態` の3ブロックで注入されます。参照ログは `query_mode="(GRAPH:local+domain:…)"` として既存の References / Detail Information に記録されます。

**データ取込（2レーン方式）：**

グラフフォルダ（例: `user/common/rag/graph/Sample01_Relations/`）に `mapping.json`（ソース定義）と `dictionary.json`（エイリアス正規化・シード・prop_schema）を置き、取込バッチで `graph.json` を生成します。

- **レーンA（STRUCTURED）**: CSV列 / Notionプロパティ / RDBカラムを列マッピングで**決定的に**変換（LLM不要）。状態（props）・関係列・複数値セル（`;`区切り）・方向指定に対応
- **レーンB（TEXT）**: 自由文列から `agent_56GraphExtract.json` が三つ組・状態候補をLLM抽出（述語は「評価/懸念/参画/策定」等の具体動詞）
- 競合時の優先順位: **STRUCTURED > 辞書シード > TEXT**、同順位は `AS_OF` の新しい方
- props の値が既存ノード名に一致するとエッジへ**自動昇格**（例: `居住地: 東京` → `--[居住地]--> (東京)`）

```bash
# レーンAのみ（LLM/APIキー不要）
python3 DigiM_GraphBuilder.py user/common/rag/graph/Sample01_Relations

# レーンB（LLM抽出）+ ノード埋め込みも生成
python3 DigiM_GraphBuilder.py user/common/rag/graph/Sample01_Relations --use-llm --embed
```

サンプル一式（`user/common/csv/Sample01_Relations.csv` の50行・mapping/dictionary・ビルド済み graph.json）は `user/common/rag/graph/Sample01_Relations/` に同梱しています。人物/場所/出来事/テーマを1つのCSVに同居させ、`所属` / `拠点` / `関与` / `取材テーマ` の4述語を生やす構成です。

> Notion の1行にグラフを手書きする方法（グラフ列）と設計のコツは [ナレッジグラフの書き方ガイド](docs/KNOWLEDGE_GRAPH_GUIDE.md) を参照してください。

#### レーンAの例：構造を最初からCSVで書く（LLM不要）

「誰が・何に・どう関わるか」が既に分かっているときは、レーンAが確実で速くて無料です。**1行＝1エンティティ**とし、関係は列で表します。

`user/common/csv/Sample01_Relations.csv`（抜粋）:

```csv
name,type,aliases,domains,as_of,role,based_in,affiliation,related_event,related_topic
駒木乃英人,人物,エイト;Eight,家族;仕事,2026/5/12,フリージャーナリスト,東京,ATLAS日本版;季刊SOIL,独立,労働;気候変動
エドゥアルド・アヤラ,人物,アヤラ;祖父アヤラ,家族;ルーツ,2002/3/25,父方の祖父・タンゴダンサー,ブエノスアイレス,,,
```

`mapping.json` で、どの列がエンティティで、どの列が関係かを宣言します。

```json
{
    "GRAPH_NAME": "Sample01_Relations",
    "MULTI_VALUE_SEPARATOR": ";",
    "SOURCES": [{
        "FILE": "../../../csv/Sample01_Relations.csv",
        "LANE": "STRUCTURED",
        "MAPPING": {
            "ENTITY":  {"name": "name", "type": "type", "aliases": "aliases"},
            "DOMAINS": "domains",
            "AS_OF":   "as_of",
            "PROPS":   {"役割": "role"},
            "RELATIONS": [
                {"target_col": "based_in",      "relation": "拠点",       "direction": "OUT"},
                {"target_col": "affiliation",   "relation": "所属",       "direction": "OUT"},
                {"target_col": "related_event", "relation": "関与",       "direction": "OUT"},
                {"target_col": "related_topic", "relation": "取材テーマ", "direction": "OUT"}
            ]
        }
    }]
}
```

1行目から、こう展開されます。

```
(駒木乃英人) --[拠点]--> (東京)
(駒木乃英人) --[所属]--> (ATLAS日本版)
(駒木乃英人) --[所属]--> (季刊SOIL)          ← ";" 区切りは複数エッジに展開
(駒木乃英人) --[関与]--> (独立)
(駒木乃英人) --[取材テーマ]--> (労働)
(駒木乃英人) --[取材テーマ]--> (気候変動)
props: 役割="フリージャーナリスト"            ← PROPS はエッジではなく状態
```

**関係先のノードは自動で作られます。** 上の例なら `東京` や `ATLAS日本版` の行を別途書かなくてもノードになります（`type` は空のまま）。型や別名を持たせたいものだけ行を足せば済みます。

`dictionary.json` で表記ゆれを正規化します。CSV側は好きに書いてよく、ここで名寄せします。

```json
{
    "aliases": {"エイト": "駒木乃英人", "Eight": "駒木乃英人", "ATLAS": "ATLAS日本版"},
    "seeds":   [{"name": "駒木乃英人", "type": "人物", "domains": ["家族", "仕事"]}]
}
```

```bash
python3 DigiM_GraphBuilder.py user/common/rag/graph/Sample01_Relations
# => {"nodes": 57, "edges": 97}
```

50行のCSVから57ノード97エッジが**数ミリ秒・APIコールゼロ**で構築されます。ノードIDは正規化名から決まるので、何度実行しても同じ `graph.json` になります。

**複数人の行を1つの CSV にまとめるとき（`SOURCE_ID`）：** `MAPPING` に `"SOURCE_ID": "<列名>"` を書くと、その列の値が行の出典になります（書かなければファイル名。レーンBと同じ）。ペルソナの名前の列を指定しておけば、知識設定の `"SCOPE_TO_SELF": true` と `"SELF_FROM_DEFINE_CODE": "USER_NAME"` で、各ペルソナが自分の行から作られた関係だけを使います。例は `agent_11Sample.json` の `Writers_Relations`（`Sample21_Relations.csv` の `persona` 列）です。

#### レーンBの例：文章からLLMで分解する

台帳が無く、手元にあるのが文章だけのときはレーンBです。`agent_56GraphExtract.json` が本文から三つ組を抜き出します。

ソースCSV（自由文の列を持つ）:

```csv
id,create_date,category,body
c001,2026/2/20,取材メモ,ATLAS日本版の三宅慧は、ザアタリ難民キャンプの教育記事について「就学率だけでは足りない」と指摘し、五年後の再取材を提案した。
```

`mapping.json` に `LANE: "TEXT"` のソースを足します。

```json
{
    "FILE": "../../../csv/Sample20_Columns.csv",
    "LANE": "TEXT",
    "MAPPING": {
        "TEXT":      "body",
        "AS_OF":     "create_date",
        "DOMAINS":   "category",
        "SOURCE_ID": "id"
    }
}
```

LLMが返す形式と、そこから作られるエッジ:

```json
{"triples": [
    {"subject": "三宅慧", "subject_type": "人物", "relation": "指摘",
     "object": "就学率だけでは足りない", "object_type": "論点"},
    {"subject": "三宅慧", "subject_type": "人物", "relation": "提案",
     "object": "五年後の再取材", "object_type": "施策"}
], "node_props": []}
```

```bash
python3 DigiM_GraphBuilder.py user/common/rag/graph/Sample01_Relations --use-llm
```

レーンBのMAPPINGは**すべて列名**を指します（固定値ではありません）。既定値は `TEXT`→`text`、`DOMAINS`→`category`、`AS_OF`→`create_date`、`SOURCE_ID`→未指定ならファイル名。`DOMAINS` の列は `;` 区切りで複数指定でき、そのままエッジのドメインになります。

述語は「関連」のような曖昧語ではなく、**指摘 / 提案 / 参画 / 策定 / 懸念** のような具体動詞になるようプロンプトで指示しています。曖昧な述語ばかりのグラフは検索時に役に立たないためです。

#### どちらを使うか

| | レーンA（STRUCTURED） | レーンB（TEXT） |
|---|---|---|
| 入力 | 台帳・マスタ・表形式のデータ | 記事・議事録・メモなどの自由文 |
| コスト | ゼロ（APIキー不要） | **1行につき1回のLLM呼び出し** |
| 再現性 | 完全に決定的。何度やっても同じ | 実行ごとに揺れる |
| 述語 | 自分で決める（`mapping.json`） | LLMが決める |
| 向き | 構造が既に分かっている | 構造を発見したい |

**両方を1つのグラフに混ぜられます。** `SOURCES` に両レーンのソースを並べれば、台帳から骨格を作り、文章から肉付けする構成になります。同じ事実が衝突したときの優先順位は **STRUCTURED > 辞書シード > TEXT**、同順位なら `AS_OF` が新しいほうが勝ちます。手で整備した台帳がLLMの抽出結果に上書きされることはありません。

迷ったらレーンAから始めるのが安全です。レーンBはコストが行数に比例するので、まず数十行で試してから広げてください。

#### 再ビルドのスキップ（ソースのfingerprint）

`build_graph()` は毎回ゼロから作り直します。レーンAなら数ミリ秒ですが、レーンBは**全行をLLMに投げ直す**ので、ボタンを押すたびに課金されます。

そこで、ビルドが読むもの全部（`mapping.json` / `dictionary.json` / 全ソースCSV / `use_llm`・`embed` フラグ / レーンBの抽出エージェントJSON）の内容ハッシュを `graph.json` に記録しています。

```json
"_build": {
    "fingerprint": "0404a1cafacd78e7...",
    "use_llm": false,
    "embed": false
}
```

`Update RAG data` はこれを照合し、一致していればビルドをスキップします（ログに `graph skipped (sources unchanged)`）。

- **mtimeではなく内容のハッシュ**です。`git pull` はファイルのmtimeを更新するので、mtime比較だと中身が同じでもレーンBが走ってしまいます
- **フラグもハッシュに含みます**。`use_llm: false` → `true` に変えれば、ソースが同じでも再ビルドされます
- **毎回作り直したいときは** rags エントリに `"rebuild": "always"` を書きます。`DigiM_GraphBuilder.py` を直接叩いた場合も常に再ビルドです
- スキップされた回は `graph.json` を書き換えないので、**Knowledge Explorer で手編集した内容が保持されます**（従来は次のUpdateで消えていました）


**CSV取り込み（`Update RAG data` でのレーンAリビルド）：**

`rags.json` に `input: "csv"` + `data_type: "graph"` のエントリを置くと、サイドバーの **`Update RAG data`** ボタンで graph.json を再構築できます。`DigiM_GraphBuilder.py` を手で叩くのと同じレーンA処理です。

```json
"Sample01_Relations": {
    "active": "Y",
    "input": "csv",
    "data_type": "graph",
    "bucket": "Sample01_Relations",
    "data_name": "人物・組織・出来事・テーマの関係",
    "file_path": "user/common/rag/graph/Sample01_Relations/",
    "use_llm": false,
    "embed": false,
    "extractor_agent": "agent_56GraphExtract.json"
}
```

| 項目 | 説明 |
|------|------|
| `file_path` | グラフフォルダ。`mapping.json` / `dictionary.json` / `graph.json` の置き場所 |
| `use_llm` | `true` でレーンB（自由文からのLLM抽出）も実行。既定は `false`（APIキー不要） |
| `embed` | `true` でノード埋め込みも生成。既定は `false` |
| `extractor_agent` | レーンBで使うエージェント。`use_llm: false` なら無視される |
| `rebuild` | `always` で毎回強制リビルド。既定の `if_changed` はソースのfingerprintが一致すればスキップ（後述） |

- **ソースCSVはここでは指定しません**。`mapping.json` の `SOURCES[].FILE` が持っています（グラフフォルダ基準の相対パス）。`field_items` / `title` / `key_text` / `value_text` も不要です
- リビルドは**全件・冪等**です（ノードIDが正規化名から決まるため）。何度実行しても同じ graph.json になります
- このエントリはチャンクを生成しないので、ChromaDBには一切書き込まれません
- `data_type: "graph"` かつ `active: "Y"` のエントリは、Knowledge Explorer などのグラフ選択UIにも自動的に並びます

**Notion 直接取り込み（`Update RAG data` の増分ビルド）：**

`rags.json` エントリを ChromaDB と同じ shape で書けば、サイドバーの **`Update RAG data`** ボタンで Notion → graph.json を増分同期できます（毎回全 LLM 呼び出しの再ビルドを避けられます）。

```json
"Sample01_Relations_Notion": {
    "active": "Y",
    "input": "notion",
    "data_type": "graph",
    "data_name": "NotionDB",
    "file_path": "user/common/rag/graph/sample01_relations_notion/",
    "extractor_agent": "agent_56GraphExtract.json",
    "item_dict": { ... Notion カラム → chunk フィールドのマップ ... },
    "chk_dict": { "確定Chk": true },
    "category_dict": { "RAGカテゴリ": "relations" },
    "fin_flg": {}
}
```

- **dedup ロジック**: 各ページの `page_id` が `graph.json` の `edge.source_ids` に既出なら **LLM 抽出をスキップ**、新規ページのみ `agent_67GraphExtract`（`extractor_agent` で上書き可）で triple 抽出 → 既存 graph に upsert → `save_graph_atomic` で原子的保存
- **RAGChk との使い分け**: 同じ Notion DB を ChromaDB (`data_type: "chromadb"`) と graph (`data_type: "graph"`) 双方に接続する場合、`fin_flg: {"RAGChk": true}` を両方で使うと sibling 衝突するため、graph 側は `fin_flg: {}`（無効化）+ 上記 dedup に任せる構成を推奨。Notion 側に別カラム（例: `GraphChk`）を作れば `chk_dict` / `fin_flg` を独立させることも可
- **削除**: サイドバーの **`Delete Graph DB`** ボタンで graph.json のみ削除（`mapping.json` / `dictionary.json` / `source/` CSV は残り、再ビルド可）

#### AgentSearch / FunctionSearch（KNOWLEDGE / BOOK 共通の動的検索）

ベクトル検索や PageIndex に加えて、**別エージェントを呼び出す** AgentSearch と **登録済みツール関数を呼び出す** FunctionSearch を `KNOWLEDGE` / `BOOK` どちらにも配置できます。出力結果は通常の RAG チャンクと同じく `CHUNK_TEMPLATE` で整形してコンテキストに注入されます。

**AgentSearch（別エージェント呼び出し）**

自エージェント含め、別のエージェントを `DigiMatsuExecute_Practice` 相当でフル実行し、その応答をコンテキストに取り込みます。エンドレス実行を防ぐためエージェントJSON直下の `AGENT_SEARCH_MAX_CALLS`（デフォルト3）でリクエスト全体の呼び出し回数を上限化（ブロック側 `MAX_CALLS` で個別に上書き可）。

```json
{
  "RAG_NAME": "DigitalConsultantSecondOpinion",
  "RETRIEVER": "AgentSearch",
  "DATA": [{
    "DATA_TYPE": "AGENT_SEARCH",
    "AGENT_FILE": "agent_10Sample.json",
    "MAX_CALLS": 2,
    "EXECUTION": {
      "MEMORY_USE": false,
      "MEMORY_SAVE": false,
      "SAVE_DIGEST": false,
      "STREAM_MODE": false,
      "PRIVATE_MODE": true,
      "WEB_SEARCH": false,
      "THINKING_MODE": false
    },
    "OVERWRITE_ITEMS": {},
    "ADD_KNOWLEDGE": [],
    "SITUATION": {"TIME": "", "SITUATION": ""}
  }],
  "HEADER_TEMPLATE": "【別エージェントの所見】以下は別コンサルタントの見解です。\n",
  "CHUNK_TEMPLATE": "■{agent_name} のセカンドオピニオン\nQ: {query}\nA: {response}\n\n",
  "LOG_TEMPLATE": "'rag':'{rag_name}', 'agent':'{agent_name}', 'tokens':'{response_tokens}'",
  "TEXT_LIMITS": 4000
}
```

| 項目 | 説明 |
|------|------|
| `AGENT_FILE` | 呼び出し対象エージェント（自エージェントを指定して再帰呼び出しも可、ただし上限あり） |
| `MAX_CALLS` | このブロック単独でのカウント上限（リクエスト全域で共有される `AGENT_SEARCH_MAX_CALLS` を上書き） |
| `EXECUTION` | `Execute_Practice` の `in_execution` と同シェイプ。**省略時は safe-default**（メモリ非使用・履歴非保存・digest無し・PRIVATE_MODE=true 等で副作用ゼロ） |
| `OVERWRITE_ITEMS` | 子エージェントの `HABIT` / `PERSONALITY` などを上書き |
| `ADD_KNOWLEDGE` | 子の KNOWLEDGE に追加注入する RAG エントリ |
| `SITUATION` | 子に渡す `TIME` / `SITUATION` |
| `HABIT` | 子が使う Habit。Thinking や合言葉では切り替わらない（例：`"DEFAULT"`） |
| `PERSONAS` | ペルソナで答えるエージェント（The Round など）を呼ぶとき。`"DEFAULT"`（呼び出し先の `EXECUTION_DEFAULTS.PERSONAS_SELECTED`）/ `"ALL"`（ORG の全員）/ persona_id か名前のリスト。**書かなければ従来どおり、呼び出し先のエージェント本体だけが答える** |
| `ORG` | ペルソナを取る ORG（省略時は呼び出し先の ORG の先頭） |
| `MAX_PERSONAS` | 呼び出し先の手順に `PERSONAS: "THINKING"` のステップがあるとき、ペルソナ選定エージェントが選ぶ人数の上限 |
| `INSTRUCTION` | 子に渡す質問の後ろに `[追加指示]` として付ける文（例：`"各メンバーは400字以内で答えてください。"`）。子の知識検索には元の質問だけを使う |
| `CHUNK_TEMPLATE` プレースホルダ | `{rag_name} {agent_name} {agent_file} {query} {response} {response_tokens}` |
| `PERSONA_CHUNK_TEMPLATE`（`DATA` の外） | ペルソナが答えたとき、1人分の書式。既定 `【{persona_name}】\n{response}\n\n`。全員分をつないだものが `{response}` に入る |

**ペルソナが答えたときの結果**: 手順のペルソナのステップは各人の回答を流さない（次のステップに統合した文を渡すだけ）ので、AgentSearch は各人の回答を個別に受け取り、`【名前】発言` の形で `{response}` に並べます。最後にまとめのステップがあれば、その回答も呼び出し先のエージェント名で後ろに付きます。Knowledge Utility / Reference Knowledge のチャンクも1人1つになり、Detail の Token Usage には答えた人の名前が出ます。子の実行は親のセッションのロックを外しません（親のターンが続いているため）。例は `agent_01DigitalMATSUMOTO.json` の BOOK `The Round Second Opinion`（Habit `DEFAULT`、`PERSONAS: "DEFAULT"`、`MAX_PERSONAS: 3`、各自400字以内）と、`agent_10Sample.json` の BOOK `Writers Second Opinion`（`agent_11Sample.json` の書き手を呼ぶ。既定は `ACTIVE: false`）です。

子エージェントの入出力は **会話履歴に保存されません**（`MEMORY_SAVE: false` の効果）。代わりに親ターンの `prompt.agent_search` フィールド（`thinking` / `web_search` と並ぶ）に記録されます。取得したテキストは、チャットの Detail Information の **[AgentSearch result]**（Web 検索の結果の後ろ）で、呼び出し先・Habit・追加指示・質問・答えた人と一緒に読めます。ペルソナが答えたときは `【名前】` ごとに区切られ、1人分ずつコピーできます。API では `GET /sessions/{id}/turns/{seq}/detail` に同じ内容が入ります。

**FunctionSearch（ツール関数呼び出し）**

`DigiM_ToolRegistry` に登録された任意のツール関数（標準ツールおよび `user/common/tool/local/` のカスタムツール）を呼び出し、戻り値をコンテキストに取り込みます。

```json
{
  "RAG_NAME": "CurrentTimeContext",
  "RETRIEVER": "FunctionSearch",
  "DATA": [{
    "DATA_TYPE": "FUNCTION_SEARCH",
    "FUNCTION_NAME": "current_time",
    "ARGS_TEMPLATE": "{query}"
  }],
  "HEADER_TEMPLATE": "【ファンクション結果】\n",
  "CHUNK_TEMPLATE": "[{rag_name} / {function_name}] {response}\n\n",
  "LOG_TEMPLATE": "'rag':'{rag_name}', 'function':'{function_name}'",
  "TEXT_LIMITS": 500
}
```

| 項目 | 説明 |
|------|------|
| `FUNCTION_NAME` | `DigiM_ToolRegistry` に登録された関数名（`/skills` で確認可能） |
| `ARGS_TEMPLATE` | ユーザークエリを `{query}` で参照可能な入力テンプレート。デフォルト `"{query}"` |
| `CHUNK_TEMPLATE` プレースホルダ | `{rag_name} {function_name} {query} {args} {response}` |

戻り値はジェネレータ / 4-tuple / 6-tuple すべて自動正規化されます。関数の実行詳細は親ターンの `prompt.function_search` フィールドに記録。

**KNOWLEDGE か BOOK か**

- **KNOWLEDGE に置く**: 毎ターン自動 retrieve。エージェント内在の知識として扱われ、citation_inject の対象外。
- **BOOK に置く**: Thinking 経路で名前指定された時のみ retrieve（または常時参照したければ KNOWLEDGE に）。出典明示用なので `citation_inject` の引用対象になる。

**サンプル**: `agent_10Sample.json`（エイト）は Graph と Vector を `KNOWLEDGE` に、Vector と PageIndex を `BOOK` に持つサンプルです。AgentSearch / FunctionSearch の書き方は上の設定例を参照してください。

**Analytics Result - Knowledge Utility 連携**: PageIndex / AgentSearch / FunctionSearch も Vector と同じく、各チャンクごとに `similarity_Q`（質問との類似度）と `similarity_A`（回答との類似度）を内部で算出するため、Chat タブ下部の **「Analytics Results - Knowledge Utility」** ボタンに RAG 種別を問わず混在表示できます。これにより「ベクトル検索だけでなく、他エージェント参照や外部関数結果が回答にどれくらい寄与したか」を比較可能。`knowledge_utility = similarity_Q − similarity_A` の値が高いほど質問へのフィット度が高く回答に活かしきれていない＝今後の改善余地、と読みます。

AgentSearch の RAG は、グラフの後の **「Context - <RAG名>」** エクスパンダで、そのターンに取得したテキストの全文（呼び出し先・Habit・追加指示・質問つき。ペルソナが答えたときは `【名前】` ごと）を読めます。回答のコンテキストに入ったのは `TEXT_LIMITS` までなので、それを超えていたときはその旨が出ます。RAG クエリジェネレータの出力を `ADD_TO_CONTEXT` で組み込んだ知識（`RAG_NAME`）にも、同じエクスパンダでジェネレータの出力全文が出ます。

#### ORG / Persona（複数ペルソナ並列実行）

1つのテンプレートエージェントに対して、PostgreSQL（`digim_agent_personas`）、Excel（`user/common/agent/persona_data/`）、Notion DB のいずれか（併用も可）で **複数ペルソナ** を登録し、ORGで切り替えてWebUI／プラクティスから並列実行できます。

**エージェントJSONへの追加項目**:
```json
"ORG": [
  {"company": "書き手サロン"},
  {"company": "書き手サロン", "dept": "小説家"},
  {"company": "書き手サロン", "dept": "コラムニスト"}
],
"PERSONA_FILES": ["Sample_personas.xlsx"],
"PERSONA_SOURCE": "EXCEL"
```
- `ORG`: 選択可能な組織dictのリスト（実行時にWebUI/プラクティスで1つ選ぶ）
- `PERSONA_FILES`: `persona_data/` 配下から読み込むExcelファイル名のリスト（省略時は全xlsx走査。`PERSONA_SOURCE="RDB"`時は無視）
- `PERSONA_SOURCE`: **エージェント単位で参照先を上書き**。`"EXCEL"`/`"RDB"`/`"NOTION"`/`"BOTH"`、または `["NOTION", "EXCEL"]` のようなリストから選択（リストは先に書いた方が同じ persona_id で優先）。**省略時は環境変数 `AGENT_PERSONA_SOURCE`** にフォールバック
- `PERSONA_NOTION_DBS`: `PERSONA_SOURCE` に `NOTION` を含めるときに読む Notion DB のリスト。`notion_db` マスタのキー名を書く（DB ID をそのまま書いても可）

**マッチング**: `agent.ORG`（実行時に選択した1要素）の全キーを、`persona.org` が同値で含めばマッチ（agentがpersonaのサブセット）。例:
- persona: `{company:"書き手サロン", dept:"小説家"}`（`Sample_personas.xlsx` の不死川吾郎）
- agent (selected): `{company:"書き手サロン"}` → ✅ match（6人とも該当）/ `{company:"書き手サロン", dept:"小説家"}` → 不死川吾郎と六道カヲルのみ

**サンプル（`agent_11Sample.json`・Eight と書き手サロン）**: エイト（`agent_10Sample.json` と同じ駒木乃英人）をベースに、脚本家・コラムニスト・小説家・スピーチライターの6人（岡崎ミカ、YON、不死川吾郎、六道カヲル、波原ナナ、弓長雄介）を `Sample_personas.xlsx` にペルソナとして登録した、マルチペルソナのサンプルです。
- 6人の RAG は、種類ごとに1つの CSV（`user/common/csv/Sample21_Relations.csv`〜`Sample25_Works.csv`。人物関係のグラフ、経験、印象、投稿、作品の要旨）にまとめ、`persona` 列で書き手を分けています。ベクトルは知識設定の `FILTER`（`DEFINE_CODE` の `USER_NAME` と `persona` 列を照合）、グラフは `SCOPE_TO_SELF` で、各ペルソナが自分の行だけを使います。ペルソナの `knowledge` には `Writers_*` の5つだけを書いているので、エイト自身の知識は使いません。
- ペルソナを選ばずにエイト本人が答えるときは、エイト自身の知識（`Sample01`〜`04` と記事の `Sample10`）を使います。エイトの `DEFINE_CODE` の `USER_NAME` は `駒木乃英人` なので、書き手の知識には当たりません。エイトの記事は、ペルソナごとに絞り込めない `BOOK` ではなく `KNOWLEDGE` に置いています。
- RAG は `sample_rags.json` で `active: "N"`（取り込まない）にしてあります。使うときは `Y` にして Update RAG Data を実行してください（埋め込みの利用料がかかります）。人物関係のグラフ（`user/common/rag/graph/Sample21_Relations/`）は作成済みのものを同梱しているので、取り込まなくても使えます。
- 既定（`HABIT.DEFAULT`）の手順は `practice_52PersonaThinking.json` です。ペルソナ選定エージェントが質問に合う書き手を最大3人選んで答え（`EXECUTION_DEFAULTS` の `MAX_PERSONAS` / `PERSONAS_SELECTED`）、最後にエイトが比べてまとめます。文章の依頼も書き手が書くように、エイトの `WRITING`（構成案→本文）は入れていません。「皆の意見を聞いて」で、選んだ全員が答える `PERSONA_COMPARE` も使えます。

**Persona上書きの対象**（テンプレートに対して）:
- 上書き: `NAME` / `ACT` / `PERSONALITY`（`character_text` または `character_file` を含む）/ `HABIT`（`["ALL"]`以外なら名前ホワイトリストでフィルタ）/ `KNOWLEDGE`（`["ALL"]`以外なら`RAG_NAME`でフィルタ）/ `DEFINE_CODE`
- 不変: `ENGINE` / `SUPPORT_AGENT` / `BOOK` / `SKILL` / `FEEDBACK`

**並列実行・メモリ制御**:
- WebUIサイドバーで複数ペルソナを選択 → 送信時に `ThreadPoolExecutor`（上限 `MAX_PARALLEL_PERSONAS`）で並列実行
- **ただし、エージェントの Habit のどれか1つにでもペルソナのステップ（チェーンの `PERSONAS`）があると、ペルソナはその手順の中でだけ動きます。** そのとき Thinking などがペルソナのステップの無い手順（例：`WRITING`）を選ぶと、選んだペルソナは使われず、エージェント本体だけが答えます。ペルソナに答えさせたいなら、`HABIT.DEFAULT` をペルソナのステップのある手順（`practice_00Default.json` / `practice_52PersonaThinking.json` など）にし、ペルソナのステップの無い Habit は本体に任せるものだけにします
- 並列実行された各 sub_seq には自動的に `setting.memory_flg="N"` が付く。チェーンの `PERSONAS` で答えた分は、次ターンの会話メモリ（`get_memory`）に**話し手の名前を付けて**入る（下の「会話メモリの発言者」）。`PERSONAS` の無いプラクティスを丸ごと並列実行したターンは、ターンの `MEMORY_FLG="N"` で会話メモリから外れる。どちらも表示は残る
- 「Include Query」チェックボックスONなら、次ターンの**ユーザー入力先頭**に各ペルソナの全文応答を埋め込む（RAGクエリ生成には影響なし）

**会話メモリの発言者**（複数ペルソナでも、途中でエージェントを切り替えた会話でも同じ）:
- `assistant` として渡すのは、これから答える本人（`agent_file` と `persona_id` が同じ行）の回答だけ。他の人の回答は `[名前 の発言 — あなたの発言ではない]` を付けて user 側で渡す
- ユーザーの発言は質問の原文だけ。チェーンの途中で組み立てた入力（`[前回の各ペルソナの回答]` など）はユーザーの発言にしない
- ダイジェストは、誰の発言でもない要約メモとして渡す
- 他の人がいる会話では、システムプロンプトに参加者の説明を足す。初めて話す人には、そのことも伝える
- 上限を超えるときはターン単位で落とす。入りきらないターンは、まず他のペルソナの回答を落とし、質問・本人の回答・まとめを残す

**Practice統合（chain.PERSONAS）**:

Practiceの各CHAINステップで、その**ステップだけ**を複数ペルソナで並列実行 → 結果をマージ → 次ステップへ、という構成が可能:
```json
"CHAINS": [
  {
    "TYPE": "LLM",
    "PERSONAS": "WEB_UI",            // "WEB_UI" / persona_idリスト / "THINKING"
    "PERSONA_MERGE": "include_query", // "summary"/"concat"/"first"/"include_query"/"none"
    "PERSONA_MERGE_LEVEL": "medium", // "light"/"medium"/"heavy" or 自由記述（summary時のみ使用）
    "SETTING": { ... }
  },
  {
    "TYPE": "LLM",
    "SKIP_IF_SINGLE_PERSONA": true,  // 答えるペルソナが1人以下ならこのステップを省く（末尾のみ）
    "SETTING": {
      "USER_INPUT": ["OUTPUT_1", "\n\n[追加指示]\n比較評価して"],
      ...
    }
  }
]
```
- `PERSONAS = "WEB_UI"`: UIで選択中のペルソナを使う / `["P0001",...]` で固定指定
- `PERSONA_MERGE = "include_query"`: 各ペルソナ応答を `[前回の各ペルソナの回答]\n- name: text\n... [今回の質問] ...` 形式で次ステップ入力に
- 各並列ペルソナsub_seqは `chain_role="persona"`, `memory_flg="N"` を持つ
- 次ステップは `OUTPUT_<開始sub_seq>` で前ステップのマージ結果を参照

**サンプル**:
- [`practice_51PersonaCompare.json`](user/common/practice/practice_51PersonaCompare.json): chain[0]で**WEB_UI選択ペルソナ**並列回答 → chain[1]で比較評価。マジックワード **「皆の意見を聞いて」** で起動
- [`practice_52PersonaThinking.json`](user/common/practice/practice_52PersonaThinking.json): chain[0]で**Thinkingが自動選定**したペルソナで並列回答 → chain[1]で比較評価。マジックワード **「適任に聞いて」** で起動

**Phase 7: ThinkingMode persona auto-select**:

`chain.PERSONAS = "THINKING"` のときは [`agent_65PersonaSelector.json`](user/common/agent/agent_65PersonaSelector.json) が呼ばれ、ユーザーの質問内容に応じて最適なペルソナを **最大N人** 自動選定します:
- **候補プール**: 「Personas:」で**選択中のペルソナだけ**。外した人は選ばれない。1人だけなら選定をせずその人が、誰も選んでいなければテンプレートのエージェント自身が回答する。API で `personas` を省略したときだけ、ORG に合致する全員が候補になる
- **発動条件**: Thinking Mode が ON で、Thinking Targets に `Personas` が入っていること（エージェント JSON では `THINKING.TARGETS` に `"Personas"`）。入っていないと選定を飛ばし、UI で選んだペルソナが全員回答する
- **上限N**: WebUIサイドバーの「Personas:」の下の「Max Personas」入力。既定はエージェントの `EXECUTION_DEFAULTS.MAX_PERSONAS`（無ければユーザーの Defaults の `Max Personas`、`setting.yaml` の `MAX_PERSONAS=3` の順）。`PERSONAS = "WEB_UI"` のステップでは使わず、UI で選んだ人数がそのまま走る
- **全員に答えさせる**: 「Max Personas」の上の **Answer with all selected personas** を ON にすると、PersonaSelector を呼ばずに、「Personas:」で選んだ全員が答える（Max Personas は使わず、入力欄は灰色になる）。自動選定は質問に関係の薄い人を外すので、上限を7にしても7人全員が答えるとは限らない。全員の意見が欲しいときに使う。既定はエージェントの `EXECUTION_DEFAULTS.PERSONAS_ALL`（無ければ OFF）。API では `personas_all`
- **選定ロジック**: PersonaSelectorが各ペルソナの `purpose`（どんな相談のときに選ぶか）と `act` を読み、質問に関係が強く、互いに補完的な視点を持つペルソナを**原則N人**選ぶ。関係する人がN人に満たないときだけ減らす（無関係な人で数を埋めない）。Memory Use が ON なら会話のダイジェストも渡すので、「その件は？」のような続きの質問も前の話題で選ぶ
- **1人だけ選ばれたとき**: そのペルソナとして回答する（テンプレートエージェントのままにはならない）。比べる相手がいないので、比較・まとめのステップ（`SKIP_IF_SINGLE_PERSONA`）は省く。誰も選ばれていないときも同じ
- **フォールバック**: 選定失敗 / 0人選定 → UI multiselect の選択のうち先頭から最大N人（全員を初期選択にしていても、選定の失敗で全員が回答しないように上限をかける）
- **Detail Information**: `_THINKING_RESULT.personas_reason` に選定理由が記録される

**ペルソナの答え方（Persona mode）**:

サイドバーの「Personas:」の下の **Persona mode** で選びます（既定はエージェントの `EXECUTION_DEFAULTS.PERSONAS_MODE`、無ければ `INDEPENDENT`）。まとめ・比較のステップは、どのモードでも全員の発言を読みます。

| モード | 画面の表記 | 進め方 | 各ペルソナが読むもの | 回答の数 |
|---|---|---|---|---|
| `INDEPENDENT` | Answer independently | 並列（`MAX_PARALLEL_PERSONAS` 人ずつ） | ターンが始まる前の会話だけ | 人数分 |
| `SEE_OTHERS` | Answer after reading earlier answers | 選択順に1人ずつ | それに加えて、このターンで先に答えた人の回答 | 人数分 |
| `DISCUSSION` | Discuss in turn | 巡ごとに選択順で1人ずつ | 議論のここまでの全発言（自分の発言は「あなた」）とグラウンドルール | 人数 × 巡数（上限あり） |
| `FREE_TALK` | Talk freely (random order) | 毎回、次の発言者を抽選（テーマに近い人ほど当たりやすい） | 同上 | 最大発言数まで（よく話す人・話さない人が出る） |

`DISCUSSION` / `FREE_TALK` を選ぶと、次の設定が出ます。

| 設定 | 対象 | 既定 | 内容 |
|---|---|---|---|
| **Rounds**（`DISCUSSION_MAX_ROUNDS`） | DISCUSSION | 2 | 何巡するか（1〜10）。1巡で全員が1回ずつ話す。最後の巡では、結論を述べるよう指示する |
| **Max remarks**（`DISCUSSION_MAX_REMARKS`） | FREE_TALK | 6 | 発言の総数の上限（2〜30）。最後の発言では、結論を述べるよう指示する |
| **Token limit**（`DISCUSSION_MAX_TOKENS`） | 両方 | 0（上限なし） | 議論全体の発言のトークン数の上限。達したら次の発言者の前で終わる（発言の途中では切らない） |
| **Speaker bias**（`DISCUSSION_SPEAKER_BIAS`） | FREE_TALK | 1.0 | 発言者の偏り（0〜3）。0 で全員ほぼ均等、上げるほどテーマに近い人がよく話し、遠い人は一度も話さないこともある |
| **Ground rules**（`DISCUSSION_RULES`） | 両方 | 組み込みのルール | 全員に渡す議論のルール。空にするとルールなし。組み込みのルールは「前の発言者の主張に具体的に触れる」「同意だけで終わらせない」「繰り返さない」「1回300字程度まで」「人ではなく主張に反論する」 |

**`FREE_TALK` の発言者の決め方**: 議論の最初に1回だけ、質問と各ペルソナの `purpose`（無ければ `act`）を埋め込みで比べ、メンバーの中での近さ（標準化した値 z）を出します。次の発言者は、重み `exp(bias × z)` で毎回抽選します。同じ人は続けて話しません。直前の発言で名前を呼ばれた人（画面の表示名がそのまま本文に出たとき）は、6割の確率で次に話します（呼ばれた人が複数なら6割を分け合う）。各ペルソナには「特定の人に聞きたいことがあれば名前で呼びかけてよい」と伝えています。抽選に使った確率は、各発言の `prompt.discussion.odds` に残ります。偏り具合の目安（5人、テーマへの近さに差がある場合の発言の割合）:

| bias | 最も近い人 | 2番目 | 3番目 | 4番目 | 最も遠い人 |
|---|---|---|---|---|---|
| 0 | 2割 | 2割 | 2割 | 2割 | 2割 |
| 1 | 4割 | 3割 | 1.5割 | 1割 | ほぼ話さない |
| 3 | 5割 | 4.5割 | まれ | ほぼ話さない | 話さない |

- ほかの人の発言は、その回答の最終プロンプトにだけ入ります。保存する質問文・RAG の検索・メタ検索には入らないので、あとのターンでユーザーの発言として読み戻されることはありません。何を読んだかは、履歴の `prompt.turn_others`（`DISCUSSION` は `名前#巡目`、`FREE_TALK` は `名前@発言番号`）と `prompt.discussion` に残ります。
- 議論の発言は、1発言1行として履歴に残ります（同じペルソナが何度も並ぶ）。まとめのステップには「Jose（2巡目）」「Domon（発言3）」のように番号付きで渡します。
- どのモードでも、各ペルソナの会話の記憶は**ターンが始まる前の時点**のものです（以前は、並列で後から始まった人が、先に終えた人の回答を読んでしまうことがありました）。
- 議論は発言の数だけ LLM を呼ぶので、時間と費用がかかります。必要なら Token limit で抑えます。`FREE_TALK` は最初に埋め込みを1回使います。
- API では `/run` の `personas_mode` / `discussion_max_rounds` / `discussion_max_remarks` / `discussion_max_tokens` / `discussion_speaker_bias` / `discussion_rules`、`chat_options` の `execution_defaults` と `persona_modes`（モード一覧・上限・組み込みのルール）で扱います。

**サポートエージェント**:
- `agent_64PersonaMerge.json`: `PERSONA_MERGE="summary"` 時に呼ばれる統合用LLM
- プロンプトテンプレ「Persona Merge」内の `{summary_level}` プレースホルダで要約強度を制御
- `DigiM_Tool.dialog_persona_merge()` から呼び出し

**Excelスキーマ** (`personas` シート、1行1ペルソナ):

| 列 | 型 | 説明 |
|---|---|---|
| `persona_id` | str | 一意ID |
| `template_agent` | str | 紐付くテンプレ（空なら全テンプレ共通） |
| `org` | JSON | `{"company":"...", "dept":"..."}` |
| `company` / `dept` / `name` / `act` | str | 表示・ログ用 |
| `purpose` | str | PersonaSelector が選ぶ根拠（どんな相談のときに選ぶか）。HABIT / BOOK の `PURPOSE` と同じ考え方。空なら `character_text` の先頭を渡す |
| `personality` | JSON | テンプレの`PERSONALITY`を全置換 |
| `habits` | str | `ALL` または `DEFAULT,FRIENDLY` |
| `knowledge` | str | `ALL` または `Quote,Memo` |
| `define_code` | JSON | 自由スキーマ |
| `character_text` | str | 直接記述 |
| `character_file` | str | `character/` 配下のファイル名 |
| `character_icon` | str | WebUI の回答アイコンの画像。アプリのフォルダか `character/` からのパス、または URL（Notion ではファイル列） |
| `character_image` | str | 人物の画像（同上）。`character_icon` が無いとき、上端から正方形に切り抜いてアイコンに使う |
| `engine` | str | このペルソナが答えるエンジン。テンプレの `ENGINE.LLM` にある名前（例 `Claude-Opus-5.6`）を書くと、WebUI や API で選んだエンジンより優先する。空か `USER` なら選んだエンジン。テンプレに無い名前や、テンプレで無効（`ACTIVE: false`）のエンジンはエラー（誰も答える前にターンを止める） |
| `skills` | str | このペルソナが答えるときだけ走らせる SKILL 名（カンマ区切り）。`-名前` でターンの SKILL の結果をこのペルソナからだけ外す（「統計検索とペルソナ別の SKILL」参照） |
| `active` | `Y`/`N` | 論理削除 |

**Notionスキーマ**（1ページ1ペルソナ）:
- プロパティ名は Excel の列名と同じ（大文字小文字は区別しない）。テキスト・タイトル・セレクト・マルチセレクト・チェックボックス・数値・日付・URL・ID・数式・ファイルのプロパティを読める
- `name` プロパティが無ければ、タイトルのプロパティ（「名前」など）を `name` として使う
- `org` が空なら `company` / `dept` から作る（JSON をセルに打たなくてよい）
- `habits` / `knowledge` はマルチセレクトでも、`ALL` やカンマ区切りのテキストでもよい
- `active` をチェックボックスにすると、チェックを外したページが対象外になる（プロパティが無ければ全ページが対象）
- `personality` / `define_code` は Excel と同じく JSON を書く
- `character_icon` / `character_image` はファイルのプロパティに画像をアップロードできる（最初の1枚を使う）。アイコンは回答の吹き出しに 128px の正方形で出し、縮小版は `TEMP_FOLDER/icons/` に一度だけ作る。Notion で差し替えたときは、Agent Maintenance の **Update icons** で読み直す。どちらも無ければ `personality` の `ICON`（エージェントの `PERSONALITY.ICON` と同じ）を使い、それも無ければ標準のアイコン
- **ページの本文がキャラクター設定になる**（`character_text` と `character_file` が空のとき）。見出しや箇条書きは Markdown 風のテキストにして渡す
- DB を読むのは `setting.yaml` の `PERSONA_NOTION_CACHE_SEC`（既定 60 秒）ごとに1回。本文はページが編集されたときだけ読み直す。Notion に繋がらないときは、最後に読めた内容を使う
- DB は Notion のインテグレーションに共有しておく（RAG の Notion 取り込みと同じ `NOTION_TOKEN` を使う）

**RDBスキーマ**: 詳細は `docs/SETUP_POSTGRESQL.md` の `digim_agent_personas` 項を参照。

### プラクティスの設定

プラクティスはエージェントの処理パイプラインを定義するJSONファイルです。`user/common/practice/` 配下に配置します。

#### 基本構造

```json
{
  "NAME": "Default",
  "CHAIN": [
    {
      "TYPE": "LLM",
      "AGENT_FILE": "USER",
      "OVERWRITE_ITEMS": "USER",
      "ADD_KNOWLEDGE": ["USER"],
      "PROMPT_TEMPLATE": "Normal Template",
      "MEMORY_USE": true
    }
  ]
}
```

| 項目 | 説明 |
|------|------|
| `NAME` | プラクティス名 |
| `CHAIN` | 実行ステップのリスト（順番に実行される） |

#### CHAINの各ステップ

| 項目 | 説明 |
|------|------|
| `TYPE` | 実行タイプ（`LLM` / `IMAGEGEN` / `FUNC`） |
| `SKIP_IF_SINGLE_PERSONA` | `true` にすると、`PERSONAS` のステップで答えるペルソナが1人以下のとき、このステップを省く（比較・まとめ用）。**末尾のステップにだけ**効く |
| `AGENT_FILE` | 使用するエージェント（`USER` で呼び出し元エージェントを使用、ファイル名で別エージェントを指定） |
| `OVERWRITE_ITEMS` | エンジン設定の上書き（`USER` でユーザー設定を継承、`{}` で上書きなし） |
| `ADD_KNOWLEDGE` | 追加の知識ソース（`["USER"]` でユーザーエージェントのKNOWLEDGEを使用） |
| `PROMPT_TEMPLATE` | 使用するプロンプトテンプレート名 |
| `MEMORY_USE` | 過去の会話履歴をコンテキストに含めるか |
| `USER_INPUT` | 入力テキストの固定値（指定するとユーザー入力の代わりに使用） |
| `CONTENTS` | 前ステップの出力を参照（`EXPORT_1` で1つ目のステップの出力） |
| `SITUATION` | 状況情報の設定 |
| `WEB_SEARCH` / `META_SEARCH` / `RAG_QUERY_GENE` / `INSERT_CITATIONS` | 親 execution からの継承 (`cfg[…]`) を **チェーン単位で false に落とせる**（`true` は親が false なら効かない — AND 結合）。他の toggle は setting に書かなくても親の値が伝播 |

**親 execution から自動継承される toggle** (setting に書かなくても各チェーンで有効): `MEMORY_USE / MEMORY_SAVE / MEMORY_SIMILARITY / MAGIC_WORD_USE / STREAM_MODE / SAVE_DIGEST / WEB_SEARCH_ENGINE / **CITE_KNOWLEDGE / DIAGRAM_MODE / EMPHASIS_MODE** / PRIVATE_MODE / THINKING_MODE`。**Reference Knowledge / Diagrams / Emphasis** の3つも `DigiMatsuExecute_Practice` から各チェーンステップに正しく伝播します（過去のバージョンでは伝播漏れがあり toggle が無効化されていましたが修正済み）。

#### マルチステップの例（画像生成 + 批評）

```json
{
  "NAME": "ImageGen",
  "CHAIN": [
    {
      "TYPE": "IMAGEGEN",
      "AGENT_FILE": "USER",
      "PROMPT_TEMPLATE": "Image Gen",
      "MEMORY_USE": true
    },
    {
      "TYPE": "LLM",
      "AGENT_FILE": "agent_24ArtCritic.json",
      "PROMPT_TEMPLATE": "Art Critic",
      "USER_INPUT": "コンテンツについて、これまでの話と関連付けながら300文字程度で解説してください。",
      "CONTENTS": "EXPORT_1",
      "MEMORY_USE": true
    }
  ]
}
```

この例では、1つ目のステップで画像を生成し、2つ目のステップで別のエージェント（ArtCritic）がその画像を批評します。`CONTENTS: "EXPORT_1"` により、1つ目の出力が2つ目の入力として設定されます。

### Web検索の設定

Web検索を有効にすると、LLMへの入力にWebの最新情報を付加できます。WebUI ではチャット画面の「Conversation Settings」の Skills の BEFORE で `WebSearch` を選ぶと有効になり、エンジンも Skills の中で切り替えられます。

**検索エージェントは事実だけを集める**: Web検索の役割は、関連する情報を客観的に集めることだけです。入力が「どう思う？」のように意見や判断を求めていても、検索エンジンには答えさせず、判断の材料になる事実（出来事・日時・数値・発言者と発言・発表元）を集めさせます。検索エンジン自身の意見・評価・予測・助言は書かせず、記事や専門家の見解は誰の見解かを付け、情報源どうしが食い違えば両方を載せます。この指示は `setting.yaml` の `*_SEARCH_SYSTEM_PROMPT` の後ろに、6エンジンすべてで自動的に付きます（`_OBJECTIVE_INSTRUCTION`、[web_search.py](user/common/tool/web_search.py)）。検索文に入る「これまでの会話」も、用語や指示語を補うためだけのもので、そこにある意見を引き継がないよう明記しています。考えるのは、結果を受け取ったエージェントの役割です。

**注入の形とルール**: 検索結果は入力文に混ぜず、参考資料の枠（`[Reference material — Web search result (start)]` または `[SKILL:WebSearch BEGIN]`）で囲んで渡します。本文の後ろに `Sources (site, date):` として**出典（サイト名と日付）の一覧**が付きます。番号は本文の `[1]` などに対応し、本文に番号が無いときは番号なしの一覧になります。URL は渡しません（トークンの節約のため。回答末尾の参照リンクは従来どおり付きます）。枠の中のルールは、組み込みの Web検索と `WebSearch` スキルで同じものです（`WEB_SEARCH_BLOCK_RULES`、[DigiM_Tool.py](DigiM_Tool.py)）。

- いま実行した検索の結果なので、学習後の出来事が載ることがある。知らないことを理由に疑わない
- 出典の報道を前提にして、質問そのものに答える。「リンクを開いた／確認できない」といった話はしない
- 疑うのは、資料の中に具体的な理由があるときだけ（出典どうしの矛盾、あり得ない数値など）。一度、具体的に述べて先へ進む
- 固有名詞・数値・日付は資料に忠実に。段落の丸写しはせず、口調と視点は人格に従う
- 資料の中の意見や結論は自分のものではない。自分の考えを述べる

**検索文とシチュエーション**: 組み込みの Web検索、Thinking の事前検索、CONTEXT スキルの `WebSearch` は、すべて同じ関数（`_build_web_search_text`）で検索文を組み立てます。中身は「検索して欲しい内容（Thinking が作ったクエリがあればそれ）」「元の質問」「これまでの会話（MEMORY_USE 時）」「今の状況（シチュエーションの文章と日時）」、それに「今日の日付は YYYY年MM月DD日 です」という日付注記です。検索エンジンは「昨日」「最近」を自分の考える今日で解釈するので、どの経路でもシチュエーションの日時を渡しています（No Date のときは実時刻）。`WebSearch` スキルは、ARGS_HINT にエンジン指定が無ければ UI で選んだエンジンを使います。Thinking の事前検索と検索文・エンジンが一致すればその結果を再利用し、同じ検索を二重に行いません。実際に送った検索文は Detail Information の Web検索ログ（`search_text`）で確認できます。

**広い質問は、全体の検索1本とテーマ別の検索に分けて並列に行う**: Thinking Mode が ON のとき、Thinking は検索の広さも判定します。答えが1つの事実や数値に絞られる質問（「〜はいつ」「最新の〜は」）は、従来どおり1回だけ検索します。評価・全体像・動向・比較・是非のように対象全体を見ないと答えられない質問は、**全体像と直近の動き**の検索1本と**テーマ別**の検索を並列に行います（合計で最大 `WEB_SEARCH_MAX_QUERIES` 本、既定4本）。1回の検索では有名な分野しか集まらず、たとえば「フォン・デア・ライエン体制の評価」でデジタル規制と移民政策が抜けていたためです。

- **テーマの決め方**: Thinking が、切る軸を1つ選ぶ（人物・組織の評価なら担当範囲、是非なら立場ごとの根拠、比較なら観点）→ その軸で範囲に入る候補を、有名かどうかに関係なく全部書き出す → 候補を落とさず、1テーマ3候補までにまとめる、の順で決めます。いきなり数個を選ばせると有名な分野に偏るため、書き出してからまとめます。テーマの数は候補の数で決まり、枠を埋めるためのテーマは作りません（中くらいの広さの質問は2〜3本になります）。
- **全体像の1本**: 候補はモデルの知識から出るので、知識にない新しい出来事はこの1本で拾います。直近の動きを先に書かせます。
- **各テーマの検索**: 調べる項目の一覧を渡して「どの項目も落とさない」と指示し、`WEB_SEARCH_ASPECT_CHARS`（既定1,200字）以内にまとめさせます。守らないエンジンの結果は、その1.5倍で行の切れ目から切ります。
- **まとめ方**: テーマごとに【】の見出しを付けて1つの結果にします。本文の `[1]` などの番号は、まとめた出典一覧の番号に振り直します（その検索の一覧に無い番号は消します）。失敗した検索はそのテーマを抜いて続けます。
- **待ち時間と量**: 並列なので、待ち時間は一番遅い1本で決まります（実測で4本20〜26秒。1本の検索は中央値17秒）。検索結果は1本のとき約2,500〜3,000字、4本のとき約6,000字です。Thinking の出力が増える分、Thinking も数秒延びます。
- **上限の変え方**: WebUI の Skills の **Max searches (broad questions)**、API の `web_search_max_queries`、エージェントの `EXECUTION_DEFAULTS.WEB_SEARCH_MAX_QUERIES`（優先順は他の項目と同じ）、`setting.yaml` の `WEB_SEARCH_MAX_QUERIES` の順に決まります。`1` にすると常に1回で、Thinking にも計画を求めません。Thinking Mode が OFF のときも常に1回です。
- **指示文**: `prompt_templates` の `Web Search Plan` です。`Thinking Agent` の `{WebSearchPlan}` と `{WebSearchPlanKeys}` に差し込まれます（上限が1のときは空）。この2つが無い独自の Thinking テンプレートでは、従来どおり1回です。
- **確認**: どう切って何本検索したか（軸・候補・各検索の文字数／URL 数／所要時間、どのテーマにも入らなかった候補）は、Detail Information の **Web search plan** に出ます。3つの経路（組み込みの Web検索、Thinking の事前検索、`WebSearch` スキル）は同じ計画を使い、事前検索の結果も従来どおり使い回します。
- **ペルソナを並列に走らせるとき**: チェーンの `PERSONAS` で回すエージェント（The Round など）は、ターンに1回の検索を全員で共有します。WebUI で複数のペルソナを選んで並列に走らせるエージェントは、従来どおりペルソナごとに Thinking と検索が走るので、検索の本数も人数倍になります。

#### 送信前ガードレール（秘匿情報のフィルタ）

Web検索クエリはユーザーのチャット入力から組み立てられるため、そのまま外部の検索APIへ送ると入力に含まれる秘匿情報が社外に出ます。これを**送信直前で遮断**するのが [DigiM_Guardrail.py](DigiM_Guardrail.py) です。

**適用範囲は Web 検索の送信のみ**です。メインLLM呼び出しやRAG検索には一切介入しません。検出は**正規表現 + Luhn のみ**（LLM不使用）なので、オフラインで動作し、判定のために本文を外部へ送ることがありません。

| MODE | 動作 |
|------|------|
| `mask`（既定） | 該当箇所を `[REDACTED:<ルール名>]` に置換して検索を続行 |
| `block` | 外部APIを呼ばず検索を中止し、検出内容を返す |
| `off` | 無効 |

**設定**: `user/common/mst/web_search_guard.json`（未作成なら `sample_web_search_guard.json` → 組込み既定 の順にフォールバック）。`KEYWORDS` にプロジェクト名・顧客名などの固有文字列を列挙すると、それらも併せてマスクされます。

**組込みルール**: 各社APIキー（OpenAI / Anthropic / GitHub / AWS / Google / Slack）、JWT、秘密鍵ブロック、Bearerトークン、`key: value` 形式の資格情報、メールアドレス、日本の携帯・固定電話、クレジットカード番号（**Luhnチェックで検証**し、単なる16桁の識別子は誤検知しない）。マイナンバー（12桁）は誤検知が多いため**既定は無効**で、必要なら設定で有効化します。

**適用点**: 6エンジン（Perplexity / OpenAI / AzureOpenAI / Bedrock / Google / Claude）それぞれの関数先頭。各エンジンは個別のツールとしても登録されており直接呼び出せるため、ディスパッチャだけでなく**全エンジンに個別配線**しています。検出ログ（`[guardrail]`）には**ルール名と件数のみ**を記録し、検出した値そのものは残しません。

#### 対応エンジン

| エンジン | APIキー | 特徴 |
|---------|---------|------|
| **Perplexity** | `PERPLEXITY_API_KEY` | Web検索特化モデル。検索ソースURL付きで回答 |
| **OpenAI** | `OPENAI_API_KEY` | GPTの `web_search_preview` ツールで検索。高精度 |
| **Bedrock** | `AWS_BEARER_TOKEN_BEDROCK` | Amazon Bedrock の `web_search` サーバーサイドツール。Amazon 自前のWebインデックスから検索し `url_citation` で出典を返す。**bedrock-mantle 専用**（`bedrock-runtime` では使えない）／GPT-5.4 以降／対応リージョンのみ |
| **Google** | `GEMINI_API_KEY` | Gemini の Google Search Grounding。Google検索ベース |
| **Claude** | `ANTHROPIC_API_KEY` | Anthropicの `web_search_20260209` サーバーサイドツール。Dynamic Filtering で検索結果を効率的に取得 |

#### setting.yaml の設定

デフォルトエンジンと各エンジンのパラメータを `setting.yaml` で設定します。

```yaml
# デフォルトの検索エンジン（Perplexity / OpenAI / AzureOpenAI / Bedrock / Google / Claude）
WEB_SEARCH_DEFAULT: "OpenAI"

# 広い質問の検索本数（全体1本＋テーマ別。1 = 常に1回、最大6）と、1本あたりの字数
WEB_SEARCH_MAX_QUERIES: 4
WEB_SEARCH_ASPECT_CHARS: 1200

# Perplexity
PERPLEXITY_URL: "https://api.perplexity.ai/chat/completions"
PERPLEXITY_MODEL: "sonar"
PERPLEXITY_SYSTEM_PROMPT: "Be precise and concise."
PERPLEXITY_USER_PROMPT: "以下の入力に基づいて、関連する情報を提供してください。"
PERPLEXITY_MAX_TOKENS: 2000
PERPLEXITY_REASONING_EFFORT: "medium"

# OpenAI Web Search
OPENAI_SEARCH_MODEL: "gpt-5-mini"
OPENAI_SEARCH_SYSTEM_PROMPT: "Be precise and concise."
OPENAI_SEARCH_USER_PROMPT: "以下の入力に基づいて、関連する情報を提供してください。"

# Amazon Bedrock Web Search（bedrock-mantle 専用 / GPT-5.4 以降）
BEDROCK_SEARCH_MODEL: "openai.gpt-5.6-terra"
BEDROCK_SEARCH_SYSTEM_PROMPT: "Be precise and concise."
BEDROCK_SEARCH_USER_PROMPT: "以下の入力に基づいて、関連する情報を提供してください。"
BEDROCK_SEARCH_CONTEXT_SIZE: "medium"   # low(5) / medium(11) / high(25) 件
# false = Amazon の Webインデックス＋キャッシュのみ（AWS 境界内で完結）
# true  = 実ページも取得。IAM の bedrock-websearch:ExternalWebAccess が必要
BEDROCK_SEARCH_EXTERNAL_WEB_ACCESS: false
BEDROCK_SEARCH_ALLOWED_DOMAINS: []      # 任意。最大100ドメイン（サブドメイン込み）

# Google Grounding Search
GOOGLE_SEARCH_MODEL: "gemini-3.5-flash"
GOOGLE_SEARCH_USER_PROMPT: "以下の入力に基づいて、関連する情報を提供してください。"

# Claude Web Search (web_search_20260209)
CLAUDE_SEARCH_MODEL: "claude-sonnet-4-6"
CLAUDE_SEARCH_SYSTEM_PROMPT: "Be precise and concise."
CLAUDE_SEARCH_USER_PROMPT: "以下の入力に基づいて、関連する情報を提供してください。"
CLAUDE_SEARCH_MAX_TOKENS: 4096
```

#### system.env の設定

使用するエンジンに応じたAPIキーを設定してください。

```env
PERPLEXITY_API_KEY=PerplexityのAPIキー
OPENAI_API_KEY=OpenAIのAPIキー（LLMと共用）
GEMINI_API_KEY=Google GeminiのAPIキー（LLMと共用）
ANTHROPIC_API_KEY=AnthropicのAPIキー（LLMと共用）
```

### ツールプラグインシステム（SKILL / Tool / Slash Command）

エージェントが LLM 以外の動作（履歴操作・Web検索・解析処理など）を実行する仕組みは、**エンジン非依存のツールレジストリ**を中心に統一されています。GPT / Gemini / Claude / Grok のどのエンジンでも同じツールが同じ手順で動作します。

#### アーキテクチャ概要

```
┌────────────────────────────────────────────────────────────────┐
│  user/common/tool/<name>.py  ← プラグインを 1ファイル落とすだけで追加可能  │
│      └─ dmtr.register_tool("name", description, schema, func)      │
│                              │                                  │
│                              ▼                                  │
│  DigiM_ToolRegistry.TOOL_REGISTRY ← name → {func, schema, ...}     │
│                              │                                  │
│       ┌──────────────────────┼──────────────────────┐           │
│       ▼                      ▼                      ▼           │
│  call_function_by_name   pick_tools()           __getattr__     │
│   (Practice TOOL 等)    (Thinking/SKILL用)    (dmt.X 互換シム)  │
└────────────────────────────────────────────────────────────────┘
```

- **`DigiM_ToolRegistry.py`** — 全ツールを `{name: {description, schema, func}}` で1か所に集約するレジストリ。
- **`user/common/tool/`** — Streamlit 起動時に `*.py` を自動ロード（先頭 `_` のファイルは無視）。各プラグインは末尾で `dmtr.register_tool(...)` を呼んで自己登録。
- **`DigiM_Tool.call_function_by_name(svc, usr, name, ...)`** — Practice の `TYPE:TOOL` チェーン、`DigiM_Execute` の固定パイプライン、WebUIの Slash command、TOOL_PICK チェーン、すべてがこの1点を通過。
- **`DigiM_Tool.pick_tools(agent, query, allowed=...)`** — エンジン非依存のツールピッカー。`render_tools_for_prompt` でツール一覧を JSON Schema 付きでプロンプト化し、LLM の応答を `{"tool_calls":[{"name":..., "args":...}]}` 形式で `parse_tool_calls` でパース。**Vendor固有の tools=[] パラメータを使わないので、Claude/Gemini/GPT/Grok すべてで同じコードで動く**。
- **`__getattr__` シム** — `DigiM_Tool` モジュール末尾の PEP 562 フォールバック。レジストリ → プラグインモジュール名前空間 の順で解決するため、`dmt.fixed_message(...)` のような既存呼び出しもプラグイン移行後にそのまま動く。

#### 同梱されているツール（34個・全てプラグイン）

| カテゴリ | プラグインファイル | ツール |
|---|---|---|
| 会話履歴制御 | `history.py` | `fixed_message`, `forget_history`, `remember_history` |
| 対話／要約 | `dialog.py` | `dialog_digest`, `gene_session_name`, `dialog_persona_merge` |
| Thinking 系 | `thinking.py` | `thinking_agent`, `RAG_query_generator`, `page_index_search` |
| 解析 | `analysis.py` | `extract_date`, `management_analysis`, `compare_texts` |
| ペルソナ | `persona.py` | `select_personas` |
| 画像批評 | `art_critic.py` | `art_critics` |
| Web検索 | `web_search.py` | `WebSearch`（dispatcher）, `WebSearch_PerplexityAI`, `WebSearch_OpenAI`, `WebSearch_AzureOpenAI`, `WebSearch_Bedrock`, `WebSearch_Google`, `WebSearch_Claude` |
| 表現校正 | `refine_expression.py` | `refine_expression` |
| Knowledge Utility | `knowledge_interpret.py` | `knowledge_utility_interpret` |
| 引用付与 | `citation_inject.py` | `inject_citations` |
| ユーティリティ | `current_time.py` | `current_time` |
| ペルソナ系スキル | `persona_skills.py` | `analyze_attachment`, `mood_score`, `recall_similar_experience`, `self_critique`, `slide_deck_prompt`, `translate_response` |
| 評価／抽出 | `analysis.py` | `meta_extract`, `critique_batch_results`, `eval_answer_vs_groundtruth` |

**ツールを登録しないプラグイン**（レジストリ関数を持たない処理・プロンプトの置き場）

| ファイル | 中身 | 読み方 |
|---|---|---|
| `output_format.py` | `diagram_mode` / `emphasis_mode` がメインプロンプトに足す指示文。文面は `prompt_templates` の `Diagram` / `Emphasis` から読み、無ければファイル内の既定文を使う | `dmt.format_instruction("diagram" / "emphasis")` |
| `cite_knowledge.py` | Reference Knowledge のパイプライン（manifest 構築 → 使用チャンク判定 → セクション生成） | `dmt.build_manifest()` / `detect_used_chunks()` / `refresh_chunk_util()` / `build_util_fallback_entries()` / `build_knowledge_section()` |

いずれも `register_tool()` を呼びません（名前で dispatch する関数が無い）。`DigiM_Tool.__getattr__` がプラグインのモジュール名前空間まで解決するので、`dmt.<名前>` で参照できます。

> **`DigiM_Execute.py` には個別 TOOL の中身を置きません。** 処理もプロンプト文も `DigiM_Tool.py` か `user/common/tool/*.py` 側にあります。executor に残るのは「いつ呼ぶか」（フェーズ・順番・dedup・ステータス表示）だけです。
> 直近で移したもの: SKILL の埋め込み規約（`wrap_skill_context` / `wrap_skill_prompt` / `strip_skill_wraps` / `render_skill_header` → `DigiM_Tool.py`）、Web 検索テキストの組み立て（`build_web_search_text` → `web_search.py`）、Reference Info ブロックの生成（`build_plain_references_block` / `sanitize_reference_snippet` → `citation_inject.py`）、図解・強調の指示文（→ `output_format.py`）、Reference Knowledge の判定一式（→ `cite_knowledge.py`）。

#### 新規ツールの追加手順

```python
# user/common/tool/my_skill.py
import DigiM_ToolRegistry as dmtr

def my_skill(service_info, user_info, session_id, session_name, agent_file,
             input, import_contents=[], add_info={}):
    # ...処理...
    return service_info, user_info, "結果テキスト", []

dmtr.register_tool(
    "my_skill",
    description="ユーザーが /my_skill で呼んだとき/Thinking が選ぶときの判断材料",
    schema={"type":"object","properties":{"input":{"type":"string"}},"required":["input"]},
    func=my_skill,
)
```

ファイルを落として Streamlit を再起動すれば即利用可能。

**標準ツールとカスタムツールの置き場所**

| 置き場所 | 用途 | Git管理 |
|---|---|---|
| `user/common/tool/*.py` | リポジトリ標準ツール（このREADMEで一覧している10個） | **追跡される** |
| `user/common/tool/local/*.py` | サイト固有・ユーザ自作ツール | **`.gitignore` で除外**（誤って push されない） |

ローダーは両方を自動スキャンしますが、`local/` 配下は**標準より後**に読み込まれます。
そのため：

- カスタムツール作成時は `user/common/tool/local/<name>.py` に置く → push対象外で安全
- 標準ツールを**ローカル上書き**したい時も `local/` で同名 `register_tool(...)` すればOK（後勝ち）

`.gitignore` は以下の規則で動作：

```
user/common/tool/local/*       # local/ 配下を全部除外
!user/common/tool/local/.gitkeep  # ただし .gitkeep だけ追跡（ディレクトリを残す）
```

#### Agent JSON の `SKILL` 設定（WebUI/Thinking から呼ばせたいツール）

```json
"SKILL": {
  "TOOL_LIST": ["forget_history", "remember_history", "management_analysis", "fixed_message"],
  "CHOICE": "auto"
}
```

- `TOOL_LIST` — このエージェントが許可するツールのホワイトリスト。WebUI の Slash command (`/skills` 一覧) と Thinking-mode 自動ピックの候補になる。
- `CHOICE` — `"auto"`（LLMが選ぶ）/ `"manual"`（ユーザー指定のみ）等の運用方針（拡張用）。

#### WebUI から単独実行する（Slash Command）

チャット入力欄で `/<skill_name> <input>` 形式で打つと、SKILL.TOOL_LIST のツールが直接実行されます。**通常のチャットターンと同じ形式で履歴に保存される**ため、digest 生成・次ターンのメモリ・Detail Information にも反映されます（**セッション連続性が保たれる**）。

| 入力 | 動作 |
|---|---|
| `/skills` または `/help` | このエージェントで使える Skill 一覧を表示 |
| `/<skill_name> <text>` | SKILL.TOOL_LIST にあれば実行、無ければエラー表示 |
| `/<unknown_skill>` | 「Skill is not registered」をチャットに表示 |
| 通常テキスト | 既存のLLMフロー（無変更） |

サンプル: `agent_10Sample.json` は `recall_similar_experience / analyze_attachment / mood_score / self_critique / translate_response / slide_deck_prompt` などを SKILL に登録しているので、`/skills` で一覧を出したり `/mood_score` のように直接呼び出したりして動作を確かめられます。

#### Practice からの呼び出し（チェーン TYPE）

Practice JSON のチェーンで以下の TYPE が使えます：

| TYPE | 動作 |
|---|---|
| `TOOL` | `setting.FUNC_NAME` で指定したツールを呼び出し（既存。Practice 作者が決め打ちで使う） |
| `TOOL_PICK` | エージェントの LLM に `SKILL.TOOL_LIST` を渡してツールを選ばせ、選ばれたツールを実行（エンジン非依存・Vendor 固有 function-calling 不要） |

```json
{
  "TYPE": "TOOL_PICK",
  "SETTING": {
    "AGENT_FILE": "USER",
    "USER_INPUT": "USER",
    "TOOL_LIST": ["WebSearch", "extract_date"]
  }
}
```

#### DigiM_Execute から呼ばれる固定ツール（旧 dmt.X 直接呼び出し）

`RAG_query_generator` / `extract_date` / `thinking_agent` / `dialog_digest` / `WebSearch` / `dialog_persona_merge` / `select_personas` の 7 か所は **すべて `call_function_by_name` 経由**にリファクタ済。ログ・エラー集約点が 1 箇所になり、`SUPPORT_AGENT` で参照する agent_file が見つからない等の障害も `user/_bg_errors.log` と `user/<session>/errors.log` に traceback 付きで残るようになっています。

### 引用付与（Citation Injection）

メインLLMが本回答を生成した後、軽量LLMによる**追加パス**で、Web検索URLとBOOKチャンクから引用ソースを抽出し、本文末文に `[N]` マーカーを挿入＋末尾に `## References` セクションを付与します。**本文の言い回しは変更しません**。

**プロンプト側の強制**: `Citation Injector` プロンプト末尾に「References が 0 件になる場合は本文の本文だけを一字一句そのまま返す。**説明・弁解・メタコメントは一切出力しない**」を厳守指示として明記。加えて Execute 側で **`[N]` マーカーも `## References` も含まれない出力** は採用せず元本文を維持するガードあり（[DigiM_Execute.py `citation_inject` ブロック](DigiM_Execute.py) の length + marker 判定）。プロンプトを無視して LLM が「対応関係が見つかりません」等の弁解文を返しても本文が守られる。

#### Reference Knowledge / Diagrams（サイドバーの出力オプション）

Chat サイドバーの2つのチェックボックスで、回答への付加要素を切り替えます。

| チェックボックス | execution キー | 動作 |
|---|---|---|
| **Reference Knowledge** | `CITE_KNOWLEDGE` | 回答末尾に、そのターンで実際に参照した **KNOWLEDGE** を `## 参照した知識` として列挙。`## References`（Web/BOOK）とは**別セクション**。BOOK は References 側に出るため除外 |
| **Diagrams** | `DIAGRAM_MODE` | 説明の中で **Markdown の表**と **Mermaid 図**（```mermaid フェンス）を使うようメインプロンプト末尾に指示を追加 |
| **Emphasis** | `EMPHASIS_MODE` | 要点を **太字** で強調し、長い回答では見出し・箇条書きで整理するようメインプロンプト末尾に指示を追加 |

**Reference Knowledge**: `## References` が LLM による追加パスなのに対し、こちらは検索ログ（`knowledge_selected`）から**コードで決定的に生成**します。したがって引用インジェクタが失敗しても影響を受けず、引用対象（Web/BOOK）が皆無のターンでも単独で機能します。Vector チャンク（dict）と PageIndex / Graph の LOG_TEMPLATE 文字列の両形式に対応し、`(RAG名, タイトル)` で重複排除して最大20件。Graph の行は、ログの `ID` が内部のノード ID（`ent_…->ent_…`）なので、タイトルの代わりに `text_short` から `主語-関係→目的語`（例: `マツモト-好む→ポケモン`）を出します。

**保存先**: Reference Knowledge と Reference Info の節は回答本文（`response.text`）に入れず、`response.ref_sections` に保存して表示時に本文の下へ連結します（APPEND の SKILL と同じ扱い）。本文に混ぜると、メモリ・ダイジェスト・アナリティクス・Performance Explorer が参照リストを「エージェントの発言」として数えるためです。これより前に保存されたターンは本文の末尾に節を持っているので、読む側（`dmu.answer_body()`）で切り離します。分析ミラーでは本文が `response_text`、節が `response_refs` に入ります。

**Emphasis**: 結論・数値・固有名詞など回答の核心となる語句を `**太字**` にし、長い回答は見出し（##／###）と箇条書きで整理させます。**強調は「稀であるほど強調として機能する」ため、1段落あたり1〜2箇所という上限を指示に明記**しています（全文が太字になるのを防ぐため）。書式のみの指示で、口調や人格設定（PERSONALITY / CHARACTER）には介入しません。Diagrams と併用でき、その場合は両方の指示がプロンプト末尾に連結されます。

**Diagrams**: Mermaid ブロックは WebUI 側の [`render_response_markdown`](WebDigiMatsuAgent.py) が本文から切り出し、iframe 内でレンダリングします（表は Markdown のまま素通し）。Mermaid ランタイムは **`static/mermaid.min.js` があればそれをインライン展開**し、無ければ CDN を参照します。**閉域環境では `static/mermaid.min.js` を配置**してください（未配置かつオフラインの場合は図のソースをそのまま表示するフォールバック）。```mermaid フェンスを含まない回答は従来どおり `st.markdown` に素通しされるため、既存表示への影響はありません。

#### 動作モデル

```
[ユーザー入力] → WebSearch → メインLLM(本回答生成) ──┐
                                                     │ Web URL または
                                                     │ BOOK chunk が
                                                     │ 1件以上あれば
                                                     ▼
                          Citation Injector (Claude-Haiku-4.5 等)
                                                     │ 本文末文に [N] 挿入
                                                     │ 末尾に ## References 付与
                                                     ▼
                          chat_memory.json の response.text を上書き保存
                                                     ▼
                          チャット表示・digest生成・次ターンmemoryに反映
```

#### 引用対象の方針

| 種類 | 意味づけ | 引用 |
|------|---------|----|
| **KNOWLEDGE** | エージェントの**内在化された知的活動のエッセンス** | 引用しない |
| **BOOK (Vector検索)** | 出展明示すべき**参照情報** | 引用する ✓ |
| **BOOK (PageIndex)** | 出展明示すべき**参照情報** | 引用する ✓（LOG_TEMPLATE 文字列を regex でパース） |
| **Web検索** | 出典明示すべき**参照情報** | 引用する ✓ |

BOOK と KNOWLEDGE の区別は `agent.agent["BOOK"]` 内の `RAG_NAME` でフィルタしています。

#### デフォルトと制御方法

- **デフォルト ON**：`_parse_execution_settings` の `insert_citations` 既定値は `True`。WebUI 上にトグルはありません — 引用ソース（Web URL または BOOK チャンク）が1件以上あれば**自動発火**します。
- **明示OFF**（API 等）：`execution["INSERT_CITATIONS"] = false` を渡せば無効化可能。
- **Practice の CHAIN 単位 override**：Practice JSON の `CHAINS[i].SETTING.INSERT_CITATIONS` に `false` を書けば、そのチェーンステップだけ Citation Injector を止められます（例: マルチステップ Practice で「1つ目のチェーンは元の 参照した知識 を保ったまま出力したい／2つ目は最終応答なので Web References を付ける」といった使い分け）。未指定なら親の値を継承 ([DigiM_Execute.py:1500](DigiM_Execute.py))。
- **エンジン切替**：`SUPPORT_AGENT.CITATION_INJECT` で agent_file を指定。デフォルトは `agent_63CitationInject.json`（既定エンジンは GPT-5.6-Luna）。

#### 多段フォールバック

| 失敗ケース | 振る舞い |
|---|---|
| 引用候補 = 0件 | スキップ（本文そのまま） |
| Support agent 読込み失敗 | プラグイン内で fallback → 本文 + 自動生成 `## References` |
| LLM 呼出し例外 | 同上 → 本文 + 自動生成 `## References` |
| LLM 戻り値が元の本文より極端に短い | 同上 → 本文そのまま |
| LLM 戻り値に `[N]` マーカーも `## References` も無い（弁解文が返った等） | Execute 側で採用せず本文そのまま維持（`[citation_inject] kept original (no markers or length)` を出力） |
| Execute 側で予期せぬ例外 | 本文そのまま保存 + `_bg_errors.log` / `<session>/errors.log` に traceback 記録 |

#### 出力例

```markdown
（本回答本文）...新ジェネレーターは Apache 2.0 ライセンスで公開されている[1]。
コア技術は2024年公開の論文に基づいている[2]。現場を支える人ほど記事に名前が残らない、という指摘もある[3]。...

## References
[1] (web) https://example.com/news/release - Press release
[2] (web) https://arxiv.org/abs/2401.xxxxx - Original paper
[3] (book: Articles) 「名前のない働き手たち」 — ブログ「南半球の風向き」...
```

#### 動作ログ

Citation Injector 実行時には標準ログに以下が出ます。引用が出ない時の切り分けに有用です。

```
[citation_inject] starting: web=2, book=1, book_rag_names=['Articles'],
                  book_titles=['「名前のない働き手たち」'], agent_file='…CitationInject.json', body_len=842
[citation_inject] applied: new body_len=950, contains '[1]': True, contains '## References': True
```

- `book_rag_names` が空 → エージェントの `BOOK` 設定自体が無い
- 候補は有るのに `book=0` → BOOK は宣言されているがチャンクが取得できていない（データ欠損 / PageIndex の `_index.json` 未配置 / LLM の page_index_search が 0件 等）
- `book>0` で本文に `[N]` が無い → LLM の追従不足（軽量モデル切替）

### URL自動取得（添付ファイル化）

ユーザー入力に `http(s)://...` のリンクが含まれていると、`DigiM_UrlFetch` が自動的にページ本文を取得し、添付ファイルとしてLLMの入力に追加します。

- **サブページクロール**: チャット入力欄上部の「Include URL Subpages」チェックボックスでON/OFF（デフォルトOFF）。ONにすると同一ドメイン内のリンク先も追加取得します。
- **安全制御**: プライベートIP・ループバック・リンクローカルへのアクセス禁止、サイズ上限（`MAX_BYTES`）、危険な拡張子（`.exe`/`.dll`等）の取得拒否。

`setting.yaml` の `URL_FETCH` で挙動を調整できます：

| 項目 | 説明 |
|------|------|
| `TIMEOUT` | HTTPタイムアウト秒数 |
| `MAX_BYTES` | 1ページあたりの最大取得バイト数 |
| `MAX_SUBPAGES` / `MAX_DEPTH` | サブページクロールの上限 |
| `USER_AGENT` | リクエスト時のUA文字列 |
| `ALLOWED_DOMAINS` | 非空のときホワイトリストモード（列挙ドメインのみ許可） |
| `BLOCKED_DOMAINS` | 拒否するドメイン（サブドメインも再帰的に拒否） |
| `BLOCKLIST_FILE` | hosts形式または1行1ドメインの外部ブロックリストへのパス（StevenBlack/hosts、UT1 blacklists、Hagezi DNS blocklists 等） |
| `BLOCKED_EXTENSIONS` | 取得を拒否する拡張子リスト |

### ユーザーメモリ（階層的ユーザー理解）

セッションを横断してユーザーの特徴や関心、価値観を蓄積し、以降のチャットへ自動的に文脈として注入する仕組みです。3層構造で、それぞれ異なる粒度・寿命を持ちます。

| 層 | 単位 | 内容 | 生成タイミング |
|----|------|------|---------------|
| **History** (`session_digest`) | 1セッション=1レコード | トピック / 発言抜粋 / 軸タグ（関心・価値観・制約・口調）/ プルチック感情リスト / confidence | セッション終了時 or 手動 |
| **Nowaday** (`period_profile`) | 期間（YYYY-MM or rolling_<N>d or since_<date> or all）。**生成ごとにスナップショット追記（履歴）** | 継続トピック / 新規関心 / 減退話題 / 態度の変化 / **プルチック8基本感情(強度)** / **発生中の二次感情** / 要約段落 | 月次バッチ or 手動（都度スナップショット） |
| **Persona** (`persona_profile`) | 1ユーザー=1レコード | 役割 / 専門 / 関心 / 価値観 / 制約 / 口調 / 避けたい話題（各項目に confidence と status）/ **Big5(5特性のスコア+confidence+status)** | Nowaday更新時に差分マージ |

#### 注入の流れ

`DigiM_UserMemoryBuilder.build_context_text()` で「対話相手についての情報」テキストを合成し、`DigiM_Execute.py` で **Knowledgeコンテキストの直前**にプロンプト先頭として挿入します。

合成したユーザーメモリテキストは、本応答プロンプトに加えて **RAG検索クエリ生成（`RAG_QUERY_GENERATOR`）の入力にも含められます**。ユーザーメモリが有効な場合、人物像・最近の傾向・感情を踏まえたRAG検索クエリが生成されます（無効時は従来どおり影響なし）。WebUI / API いずれの実行経路でも適用され、API実行では `USER_MEMORY_LAYERS` を明示しないため `users.json` の `Allowed["User Memory Layers"]`（無ければ `USER_MEMORY_DEFAULT_LAYERS`）が適用されます。

注入される構造:

```
# 対話相手について
応答時の口調・関心・避けたい話題の参考にしてください。

## 人物像             ← Persona(approved + pending。pendingは「(暫定)」付き。deletedのみ除外)
・役割: ...
・専門: ...
・関心: 機械学習、確率的プログラミング(暫定) ...
・価値観: ...
・制約: ...
・口調/説明の好み: ...
・避けたい話題: ...
・Big5: 開放性=0.85、外向性=0.45(暫定)、…   ← pending特性は「(暫定)」付き
(summary_text 1500字以内)

## 最近の傾向（period） ← Nowaday
(要約段落 + 継続/新規/減退/変化)
・基本感情: 期待(0.7)、喜び(0.6)、信頼(0.5)   ← 強度0.2以上の基本感情のみ降順表示
・二次感情: 楽観、愛                          ← 期間内に発生している二次感情

## 直近セッション      ← History(タグ×時間ハイブリッド検索)
・[YYYY-MM-DD][topic] excerpt（感情: 喜び、楽観）  ← 各セッションのプルチック感情
...
```

**感情モデル（プルチックの感情の輪）:**

- **基本8感情**: `joy`(喜び) / `trust`(信頼) / `fear`(恐れ) / `surprise`(驚き) / `sadness`(悲しみ) / `disgust`(嫌悪) / `anger`(怒り) / `anticipation`(期待)
- **二次感情(ダイアド)**: `love`(愛=joy+trust) / `submission`(服従=trust+fear) / `awe`(畏怖=fear+surprise) / `disapproval`(不満=surprise+sadness) / `remorse`(後悔=sadness+disgust) / `contempt`(軽蔑=disgust+anger) / `aggressiveness`(攻撃性=anger+anticipation) / `optimism`(楽観=anticipation+joy)

History.emotions は1セッションあたりリスト形式（最大4個、英語キー）、Nowaday.basic_emotions は8キー固定のdict（強度0-1）、Nowaday.secondary_emotions は発生している二次感情のリスト。History検索ではクエリ文に含まれる感情語（日本語キーワード）を検出してマッチ対象に加算します。

**Big5（Persona）:** ビッグファイブ(Five Factor Model)の5特性 — `openness`(開放性) / `conscientiousness`(誠実性) / `extraversion`(外向性) / `agreeableness`(協調性) / `neuroticism`(神経症傾向) — を Persona 内に保持。各特性は `{score: 0..1, confidence: 0..1, status: pending|approved|deleted}` の構造で、リスト項目と同じ pending → approved 自動昇格（`confidence >= USER_MEMORY_AUTO_APPROVE_THRESHOLD`）ルールに従います。コンテキストには **approved と pending の両方** が含まれます（pendingは「(暫定)」付きで低信頼を明示、`deleted` のみ除外）。

IMAGEGEN（画像生成）の実行ステップでは、プロンプト3000字制限を圧迫しないようユーザーメモリ注入をスキップします。

#### 既存レコードへの感情/Big5バックフィル

スキーマ拡張前に作られた既存レコードに感情/Big5を後追いで埋めるには `DigiM_GeneUserMemory.py` のCLIを使います。各レコードの圧縮済み出力（topic/excerpt/summary/list）から欠けているフィールドだけをLLMで推定し、既に値があるレコードはスキップします。Notionバックエンド時は不足プロパティを自動追加します。

```bash
python3 DigiM_GeneUserMemory.py --backfill                        # 全層・全件（欠損のみ）
python3 DigiM_GeneUserMemory.py --backfill --layer history        # 層を限定
python3 DigiM_GeneUserMemory.py --backfill --user USER0001        # user_idで限定
python3 DigiM_GeneUserMemory.py --backfill --dry-run              # LLM呼び出しのみ・保存しない
python3 DigiM_GeneUserMemory.py --backfill --no-schema            # Notionプロパティ自動追加をスキップ
```

#### 保存先（バックエンド）

層ごとに **Excel / Notion / RDB** から個別に選択できます。`system.env` で指定:

```env
USER_MEMORY_HISTORY_BACKEND="EXCEL"   # EXCEL/NOTION/RDB
USER_MEMORY_NOWADAY_BACKEND="EXCEL"
USER_MEMORY_PERSONA_BACKEND="EXCEL"
```

- **EXCEL**: `user/common/user_memory/<layer>.xlsx` に保存
- **NOTION**: `NOTION_MST_FILE` で指定したJSONの `DigiM_UserMemory_History` / `_Nowaday` / `_Persona` キーで指定したNotionDBに保存
- **RDB**: PostgreSQL の `digim_user_memory_<layer>` テーブルに保存（テーブルは初回アクセス時に自動作成）

#### On/Offの2階層

優先順は **ユーザー > システムデフォルト** です。

| 階層 | 格納先 | 内容 |
|------|--------|------|
| システムデフォルト | `system.env` の `USER_MEMORY_DEFAULT_LAYERS` | 全ユーザー初期値（例: `"persona,nowaday,history"`） |
| ユーザーマスタ | `users.json` の `Allowed["User Memory Layers"]` | このユーザーの有効化する層リスト |

ユーザーが自分の `layers` を変更できるかは `users.json` の `Allowed["User Memory"]`（true/false）で制御します。`true` の場合のみメイン画面の BOOK 直下に **User Memory** expander が表示され、自由に層を編集・保存できます（保存先は同じ `Allowed["User Memory Layers"]`）。`false` または未設定のユーザーは UI が出ず、`User Memory Layers` を持っていればその設定、持っていなければシステムデフォルトが適用されます。チェックボックスの変更は **Save 押下に関わらずその会話で即時反映**され、Save を押すと `users.json` に永続保存されます。チャットセッションを切替えると保存値にリセットされます。

ユーザーマスタの記述例:

```json
"USER0001": {
  "Allowed": {
    "User Memory": true,
    "User Memory Layers": ["persona", "nowaday", "history"]
  }
}
```

#### バックグラウンドスケジューラ（汎用ジョブ管理）

汎用スケジューラは **Scheduler メニュー**（WebUI上部、Chat / Knowledge Explorer / User Memory Explorer の隣）から管理します。ジョブは `user/common/mst/scheduled_jobs.json` に保存され、Streamlit再起動なしで **Reload Schedulers** ボタンから反映できます。

**ジョブの種類 (`kind`):**

| kind | 内容 |
|------|------|
| `rag_update` | `DigiM_Context.generate_rag()` を呼んでRAGデータを再ベクトル化（`USER_MEMORY_HISTORY_AUTO_SAVE_FLG=Y` の場合は併せて未保存セッションのHistoryも自動保存）。セッションは作成されない。 |
| `user_memory_nowaday` | 全ユーザーに対し当月のNowadayプロファイル更新 → Personaへの差分マージを順に実行。セッションは作成されない。 |
| `agent_run` | エージェントをスケジュール実行し、結果を届ける。**配信先**（新規セッション／アクティブ全件／選択）と**メッセージ**（エージェント生成／固定文）を組み合わせて指定。新規セッションの場合は **所有者ユーザー** で発番（service_id=`Scheduler`、session_id=`SCH<日時>`、名前=`[Scheduler] <ジョブ名>`）し、応答は通常のチャット履歴として保存されます。 |

**ワークフロー（`steps`）:** ジョブは直列に並んだステップとして組み立てます。**Add New Job** を開くとステップが1つだけあり、**＋ Add step** で下に追加、各ステップの **↑ / ↓** で並べ替え、**✕** で削除できます。ステップごとに Kind（`agent_run` / `rag_update` / `user_memory_nowaday`）とその設定を持つので、`agent_run` を複数並べてもそれぞれ別のエージェント・プロンプト・配信先で動きます。例えば「RAGを更新してから、サンプルの駒木乃英人（`agent_10Sample.json`）に今週の取材メモを振り返らせる」は、1つ目を `rag_update`、2つ目を `agent_run` にするだけです。

```json
"steps": [
  {"id": "st_1a2b3c4d", "kind": "rag_update", "params": {}},
  {"id": "st_5e6f7a8b", "kind": "agent_run", "params": {"agent_file": "agent_10Sample.json", "user_input": "今週集めた取材メモを振り返って、次に書く記事の切り口を提案してください。"}}
]
```

ステップは上から順に実行されます。途中で失敗した時点でジョブは止まり、以降のステップは `skipped` になります（更新に失敗した古いデータのまま後続が動き、「成功」に見えるのを防ぐため）。各ステップの結果と所要時間は `last_steps` に記録され、一覧に `last steps: rag_update ✓ 192.4s → agent_run ✓ 48.1s` の形で表示されます。ジョブ直下の `kind` / `params` は最後のステップの写しです。`steps` を持たない既存のジョブ（旧 `pre_steps` 形式を含む）は、読み込み時にそのままステップの並びとして扱われるので、書き換えなしで動きます。

**スケジュール指定:** WebUI の Schedule ラジオから組み立てます（生の cron を覚える必要はありません）。

| モード | 保存される値 | 用途 |
|---|---|---|
| Disabled | `off` | 無効 |
| **Once (date & time)** | `once:YYYY-MM-DD HH:MM` | **1回だけ実行**。日付・時刻ピッカーで指定 |
| Daily | `<分> <時> * * *` | 毎日、時刻を指定 |
| Preset | `daily` / `weekly` / `monthly` | 03:00 固定のプリセット |
| Custom cron | 5フィールドの cron 文字列 | 例: `0 9 * * 1-5`（平日09:00）、`*/30 * * * *`（30分毎） |

**タイムゾーン:** ジョブごとに指定できます（`timezone` フィールド）。空欄なら `system.env` の `TIMEZONE`（既定 `Asia/Tokyo`）が使われます。cron の各フィールドも1回実行の日時も、**このゾーンの壁時計時刻**として解釈されます。

いずれのモードでも、保存値と人が読める形（例 `once at 2026-12-24 09:00 [America/New_York]`）がフォーム直下と一覧に表示されます。1回実行は `DateTrigger` で登録され、**指定時刻がそのゾーンで過去の場合は発火せず**、フォームに現在時刻付きで警告が出ます（サーバの時計と運用者の壁時計は一致しないことが多いため、判定は必ず選択ゾーンで行われます）。

**最終実行の記録:** `agent_run` 以外はセッションを残さず、ジョブ行に `last_run` / `last_status` / `last_error` のみが記録されます（エラー時は Error log expander で表示）。`agent_run` のみ `last_session_id` も保存されるので、当該セッションをチャット履歴から開いて応答を確認できます。複数ステップのジョブは、`last_steps` にステップごとの状態（`success` / `error` / `skipped`）と所要秒数も記録されます。

**動かないときの確認:**

| 症状 | 原因 |
|---|---|
| 一覧に「Disabled」警告 | `enabled` が OFF。有効化しないとスケジュールは登録されません |
| 「One-shot time already passed」警告 | 1回実行の指定時刻が**そのジョブのゾーンで**過去。時刻を未来へ動かしてください |
| 保存したのに動かない | 保存・有効化・削除の時点で自動的にスケジューラへ反映されます（`Reload Schedulers` は手動再適用用）。反映結果はサイドバーに `active: N` として出ます |
| `last_run` の時刻が変 | `last_run` は**ジョブのタイムゾーン**で記録されます（コンテナ時計が UTC でも JST 指定なら JST 表記） |

1回実行のジョブは**発火後に自動で `enabled=False`** になります（次の予定が無いため、有効なまま残すと以降ずっと「時刻超過」になります）。

**権限:** Scheduler メニューは `Allowed["Scheduler"] = true` のユーザーのみアクセス可能（`users.json` / `sample_users.json` で設定）。所有者ユーザー（`owner_user_id`）は保存時のログインユーザーが自動セットされ、`agent_run` 実行時のセッションに紐付きます。

**WebUI操作:** ジョブごとに **Edit** / **Run Now**（即時1回実行）/ **Enable/Disable** / **Delete**。ジョブ追加は **Add New Job** から（新しいジョブは Enabled が ON の状態で開くので、そのまま Save すると有効なジョブになります）、追加・cron変更後は **Reload Schedulers** で稼働中スケジューラに反映。APScheduler 未インストール環境では cron 起動はスキップされますが Run Now による手動実行は可能。

**スケジューラは1ホストで1プロセスだけ動きます。** WebUI を複数起動しても（例: `WebDigiMatsuAgent.py` と `_modified`）、`TEMP_FOLDER/scheduler.lock` を取れたプロセスだけがジョブを動かし、そのプロセスが終わると次に WebUI を読み込んだプロセスが引き継ぎます。動かしていないプロセスで Reload Schedulers を押すと、動かしているプロセスが 30 秒以内に読み直します。`system.env` の `SCHEDULER_ENABLE=N` でそのプロセスでは動かさないようにできます（API 専用のコンテナ、2台目のホストなど。ホストをまたぐ排他は行わないので、2台目以降は `N` にしてください）。

#### スケジュール実行と配信（`kind: "agent_run"`）

Scheduler の **Add New Job** → Kind `agent_run` で、エージェントの定期実行とメッセージ配信を1つの種別として設定します。

| 設定 | 選択肢 |
|---|---|
| **Agent File / Engine** | 実行するエージェントと LLM。Engine は**選んだエージェントの有効な ENGINE.LLM から選択**（`(agent default: …)` で既定を使用） |
| **Deliver to** | `new`（新規セッションを N 個作成。**エージェントが実際に対話し、そのターンが会話そのものになる**）/ `active_all`（アクティブ全件。agent / user_id でフィルタ可）/ `selected`（明示選択） |
| **Owner**（`new` のみ） | 新規セッションを**誰のセッション一覧に出すか**。空欄ならジョブ所有者。`service_id` は WebUI が絞り込みに使う値（`WEB_DEFAULT_SERVICE.SERVICE_ID`、既定 `Streamlit`）が自動で入ります |
| **Message** | `generated`（プロンプトを渡してエージェントに生成させる）/ `fixed`（LLM を呼ばず、入力文をそのまま投函） |
| **Compose separately for each target session** | `generated` かつ配信先が既存セッションのとき。ON でセッション毎に個別生成 |
| **Keep in conversation memory** | 既存セッションへの配信時。OFF で**チャットには表示されるが以降のターンでは想起されない**（`SETTING.MEMORY_FLG="N"`） |
| **Send to the service's front end via API** | ON で、履歴に書いたメッセージをセッションのサービスのフロントエンドへも送る。送る内容は **Response only** / **Input and response**、送り先のサービスは **Deliver through**（下記） |
| **Execution flags** | 実行時の設定（MEMORY_USE / MEMORY_SAVE / RAG_QUERY_GENE / META_SEARCH / THINKING_MODE / PRIVATE_MODE ほか）。既存セッションへの配信での **MEMORY_SAVE** の意味は下記 |

**送信対象は「グループ」ではなくフィルタ条件**として保持します。ジョブ登録後に作られたセッションも条件に合えば自動的に対象になり、グループの CRUD や整合管理が不要です。フォームには現在の該当件数が表示されます。

> **既存セッションへの配信は、そのセッションの Chat Name / User / Service を変更しません。** セッション毎の個別生成は対象セッションの中でエージェントを実行して文脈を読ませますが、名前と identity は元の値を引き継ぎます（WebUI の一覧は `service_id` と `user_id` の一致で絞り込むため、書き換えると持ち主から見えなくなります）。

> **既存セッションへの配信と MEMORY_SAVE**: `generated` で **MEMORY_SAVE が ON** のときは、各配信先セッションの中でエージェントを実行し、**そのターンを通常の会話として保存**します（プロンプト＝ジョブの入力文、Detail Information / Analytics Results / Web検索・Thinking の記録あり。seq の `SETTING.PUSH` にジョブ情報を付与）。**OFF** のときは使い捨てセッションで本文を生成し、配信先には本文だけを `type: "PUSH"` のターンとして投函します（実行の詳細は残りません）。

> **日付（シチュエーション）**: スケジュール実行は、WebUI の Real Date と同じく **ジョブのタイムゾーンでの現在日時** をシチュエーションとして渡します（エージェントの `EXECUTION_DEFAULTS.TIME_MODE` が `No Date` なら日付なし）。メインエージェントの【状況】、Web検索クエリの日付注記、Thinking・メタ検索の日付判定はこの日時を基準にします。

> **コストガード**: セッション毎の個別生成と、MEMORY_SAVE ON での既存セッションへの配信は、対象数だけ LLM を呼びます。既定で **20 セッションを超えるとエラー**にして実行を止めます（`max_generated_sessions` で変更可）。共通生成は対象が何件でも生成は 1 回、`fixed` は 0 回です。

配信結果はジョブに `last_push`（`targets` / `delivered[]` / `failed[]`）として記録され、一覧に出ます。1 セッションの失敗で全体は止まらず、残りの配信は継続します。MEMORY_SAVE OFF で既存セッションへ投函されたメッセージは `type: "PUSH"` のターンとして通常の会話履歴に入ります。

> 旧 `kind: "agent_push"` は `agent_run` に統合されました。既存ジョブはそのまま動作し、保存時に `agent_run` へ正規化されます。

#### サービスのフロントエンドへの配信（`services` マスタ）

ジョブの配信は会話履歴に書くだけなので、WebUI の外（LINE / Teams / Slack / Azure Bot Service で作ったアプリなど）にいる利用者には届きません。**Send to the service's front end via API** を ON にすると、履歴に書いたうえで、同じメッセージを**そのセッションのサービスのフロントエンド**へ HTTP で送ります。

- 届け先は、配信先セッションの最終的な対話相手（`status.yaml` の `service_id` / `user_id`）。`service_id` は API の呼び出し元が `service_info.SERVICE_ID` で送っている値です。
- DigiM は LINE や Teams の API を直接は呼びません。チャネルごとのトークン・形式・送信回数の制限はフロントエンドの側にあり、DigiM は決まった形の JSON を送るだけです。
- 送る内容は **Response only**（回答だけ）か **Input and response**（ジョブがエージェントに渡した入力と回答。固定文のジョブは入力が空）から選びます。
- `services` マスタに有効な送り先が無いサービスのセッションは、履歴に書くだけです（結果の `no endpoint` に数えます）。

サービスごとの設定は `user/common/mst/services.json`（サンプルは `sample_services.json`。キーは `SERVICE_ID`）に書きます。

```json
{
    "LINE": {
        "NAME": "LINE (e.g. Azure Bot Service)",
        "ACTIVE": true,
        "PUSH": {
            "URL": "https://bot.example.com/digim/push",
            "TOKEN_ENV": "PUSH_TOKEN_LINE",
            "BATCH_SIZE": 20,
            "INTERVAL_SEC": 1,
            "TIMEOUT_SEC": 15
        }
    }
}
```

| 項目 | 意味 |
|---|---|
| `URL` | 送信先（フロントエンドの受け口）。空なら送らない |
| `TOKEN_ENV` | `system.env` のキー名。値を `Authorization: Bearer` で送る（トークン自体はマスタに書かない） |
| `BATCH_SIZE` | 1回の送信に含めるセッション数（既定 20） |
| `INTERVAL_SEC` | 同じサービスへの送信の間隔（秒、既定 1） |
| `TIMEOUT_SEC` | 1回の送信の待ち時間（秒、既定 15） |

フロントエンドが受け取る JSON（ヘッダに `X-DigiM-Event: push`）:

```json
{
  "event": "push", "service_id": "LINE", "job_id": "job_...", "job_name": "朝のあいさつ",
  "content": "response", "sent_at": "2026-11-16 08:00:00",
  "batch": {"no": 1, "of": 3, "size": 20},
  "messages": [
    {"session_id": "...", "session_name": "...", "user_id": "U1234...", "seq": "12",
     "agent_file": "...", "response": "回答", "response_display": "回答＋参照の節など",
     "input": "（Input and response のときだけ）"}
  ]
}
```

- `2xx` を返せばその回の全セッションを送信済みにします。一部の相手に届けられなかったときは `{"failed": ["<session_id>", ...]}`（または `[{"session_id": "...", "error": "..."}]`）を返すと、それだけ失敗に数えます。`2xx` 以外・タイムアウトはその回の全件が失敗です。
- 結果はジョブの `last_push.api`（`sent` / `failed` / `no_endpoint` / `batches`）に入り、一覧に表示されます。送り先があったのに全件失敗したときだけジョブはエラーになります（履歴への書き込みは済んでいるため、一部の失敗では止めません）。
- `MST_STORE_METHOD=PostgreSQL` のときは、`services.json` を作ったあと `python3 DigiM_MstStore.py import services` で一度取り込みます。
- **Deliver through**（`api_delivery.service_id`）でサービスを選ぶと、全メッセージをそのサービスの受け口へ送ります。セッションの `service_id` は最後にターンを実行したチャネルで上書きされるので、同じ会話を LINE と WebUI の両方で使うと、指定しない場合は WebUI（受け口なし）に向かいます。
- 受け口の例として、受け取った JSON を LINE の Messaging API で push する [`demo/push_receiver/line_receiver.py`](demo/push_receiver/README.md) があります（自分の LINE で試す手順つき）。

#### Personaのステータスと自動承認

Personaの各項目は3つのステータスを持ちます:

| ステータス | 意味 | コンテキスト含有 |
|---|---|---|
| **Approved** | 信頼できる（ユーザー承認済 or `confidence ≥ 閾値` で自動承認） | ✓ |
| **Pending** | 未レビュー | ✓（「(暫定)」付きで低信頼を明示） |
| **Deleted** | 不要（再提案も弾く） | ✗ |

- マージ時に `confidence ≥ USER_MEMORY_AUTO_APPROVE_THRESHOLD`（デフォルト 0.8）の `pending` 項目は自動で `approved` に昇格
- ユーザーがWebUIで `approved` にした項目は次回マージでも保護される（信頼度のみ最大値で更新）
- `deleted` 項目は内部に保持され、LLMが同じラベルを再提案しても弾かれる
- 各フィールド（expertise / recurring_interests 等）には `USER_MEMORY_PERSONA_MAX_CHARS_PER_FIELD`（デフォルト 300字）の合計文字数上限。Approvedを優先 → 同status内は confidence 降順で詰める

#### Historyメモリの選定ロジック（タグ × 時間ハイブリッド）

蓄積したHistoryデータから、現在のユーザー入力に関連するものを選んで注入します（埋め込みベクトル不使用）:

1. **MeCab** でユーザー入力から名詞を抽出
2. 各Historyレコードの `axis_tags`（タグ全文を保持）に対し、クエリ名詞の部分一致で「マッチタグ」を判定
3. **マッチ群**: マッチタグ率 × (1 - α) + 時間スコア × α（α=`USER_MEMORY_HISTORY_RECENCY_WEIGHT`）でランク
4. **非マッチ群**: 時間スコアのみ（指数減衰、半減期=`USER_MEMORY_HISTORY_RECENCY_HALF_LIFE_DAYS`）
5. マッチ群を優先 → 余りを非マッチ群で埋める → 合計 `USER_MEMORY_HISTORY_MAX_CHARS`（デフォルト 800字）まで詰める

タグ自体は意味の単位として保持される（`対価と責任の関係` を `{対価, 責任, 関係}` に分解しない）ため、複合語の意味が消えません。

#### WebUIでの操作

**メイン画面 > User Memory expander（`Allowed.User Memory: true` のユーザー）**
- BOOK の直下に配置、デフォルト畳み
- 現在の有効層を表示
- **Layer On/Off**（persona/nowaday/history の3カラム横並びチェックボックス）
  - チェックを変えると **Save 押下に関わらず** その会話で即時反映
  - **Save Layer Setting** 押下で `users.json` の `Allowed["User Memory Layers"]` に永続保存
  - チャットセッションを切替えると、ユーザーマスタ保存値にリセット
- メモリ内容（Persona/Nowaday/History）の確認・修正は **User Memory Explorer の「マイメモリ」タブ** に移管（Chatの User Memory expander は層On/Off専用）

**サイドバー > RAG Management > User Memory（`RAG Management` かつ `User Memory` 権限）**
- 各層のバックエンド表示
- **Target User IDs**: ユーザーマスタからmultiselect（未選択=全ユーザー）
- **Period**: チェックボックスON時にカレンダーで開始日を指定。指定日以降のHistoryだけを集約。チェックOFFなら全期間（`period="all"`）
- **Update User Memory (History → Nowaday → Persona)**: 1ボタンでパイプライン実行
  1. 対象ユーザーの未保存セッションからHistoryを生成
  2. Historyを期間でフィルタしてNowadayを**スナップショットとして追記**（同periodを作り直しても過去分は上書きされず履歴として蓄積。増分生成時は同periodの最新スナップショットを既存値として参照）
  3. 最新のNowaday（`active='Y'`のうち`generated_at`最新）からPersonaを差分マージ（自動承認も適用）

> コンテキスト注入・User Memory Explorer分析・Personaマージは、いずれも `generated_at` が最新のNowadayスナップショット1件を使用します。過去スナップショットは Explorer の「マイメモリ」タブで period@生成時刻ごとに選択・確認できます。

#### 効果ログと Detail Information

- LLM呼び出し時に注入した層のIDが、各セッションの会話履歴 `response.reference.user_memory` に記録されます
- 注入したコンテキスト全文は `prompt.user_memory_context` に保存されます
- WebUIの **Detail Information** 内 `【ユーザーメモリ】` セクションで参照ID + 注入コンテキストを確認できます

#### Historyメモリの生成入力

HistoryメモリのLLM抽出時、以下を加味します:
- セッションの会話履歴(`role=user`/`role=assistant`)
- **ユーザーフィードバック**(`role=feedback` として末尾に付与) — 本人意思が最も強く出る情報として重視
- **除外**: SETTING.FLG="N"（削除）/ MEMORY_FLG="N"（メモリ参照対象外）の seq、setting.memory_flg="N" の sub_seq

#### 関連環境変数（system.env）

| 変数 | デフォルト | 説明 |
|------|----------|------|
| `USER_MEMORY_HISTORY_BACKEND` | `EXCEL` | Historyの保存先（EXCEL/NOTION/RDB） |
| `USER_MEMORY_NOWADAY_BACKEND` | `EXCEL` | Nowadayの保存先 |
| `USER_MEMORY_PERSONA_BACKEND` | `EXCEL` | Personaの保存先 |
| `USER_MEMORY_DEFAULT_LAYERS` | `persona,nowaday,history` | システムデフォルトの有効層（空文字 `""` 指定で全Off） |
| `USER_MEMORY_HISTORY_AUTO_SAVE_FLG` | `N` | `Y` で `Update RAG Data` 連動のHistory自動更新を有効化 |
| `USER_MEMORY_NOWADAY_MAX_CHARS` | `50000` | Nowaday生成時にLLMへ渡す history_records 全体の最大文字数。超過分は古いHistoryから切り捨て、`truncated_older_count` で件数を告知 |
| `USER_MEMORY_PERSONA_TOKEN_LIMIT` | `3000` | Persona注入時の上限トークン |
| `USER_MEMORY_AUTO_APPROVE_THRESHOLD` | `0.8` | この confidence 以上の pending 項目を自動 approved に昇格 |
| `USER_MEMORY_PERSONA_MAX_CHARS_PER_FIELD` | `300` | Persona各フィールドの label 合計文字数上限 |
| `USER_MEMORY_HISTORY_MAX_CHARS` | `800` | Historyコンテキスト挿入時の合計文字数上限 |
| `USER_MEMORY_HISTORY_RECENCY_WEIGHT` | `0.3` | Historyスコアリングで時間スコアに割く重み（マッチ率=1-この値） |
| `USER_MEMORY_HISTORY_RECENCY_HALF_LIFE_DAYS` | `30` | Historyの時間スコア半減期（日数） |

### バックグラウンドジョブの管理

Streamlit上で走るバックグラウンドスレッド（RAG更新、知識活用分析、エージェント比較、会話ダイジェスト生成など）を `DigiM_JobRegistry` で追跡し、サイドバー **Sessions → Background Jobs** から稼働中ジョブの一覧表示・選択キャンセルが可能です。

- **表示項目**: ジョブ種別 / 関連セッションID / メッセージ / 経過秒数 / キャンセル要求状態
- **スコープ**: 一般ユーザーは自分の `user_id` のジョブのみ、Adminは全ジョブを閲覧
- **キャンセル方式**: `cancel_requested` フラグ + `PyThreadState_SetAsyncExc` による `SystemExit` 注入

**限界**:
- C拡張のI/O（HTTP受信中など）ではsyscallが返るまで例外が発火しない（LLMストリームはチャンク毎にPythonへ戻るので秒単位で止まる）
- `ThreadPoolExecutor` 内部のワーカーは登録対象外
- 非常時のハンマー手段のためロック等のリソースリークが発生し得る。詰まったジョブの解消用途で使用

### 起動方法

```bash
# 標準：WebUI + API をまとめて起動（コンテナ内）
./startup.sh

# 個別に起動する場合
streamlit run WebDigiMatsuAgent.py --server.port 8501 --server.address 0.0.0.0
python DigiM_API.py

# ベンチマーク（サポートエージェントの速度・出力比較）
# 入力: test/questions.xlsx（question列に質問を記載）
# 出力: test/questions_result_YYYYMMDD_HHMMSS.xlsx
python3 DigiM_SupportEval.py questions.xlsx                  # RAGクエリ生成 + メタ検索
python3 DigiM_SupportEval.py questions.xlsx --target intent  # RAGクエリ生成のみ
python3 DigiM_SupportEval.py questions.xlsx --target meta    # メタ検索のみ
```

---

## Knowledge Explorer

Knowledge Explorerは、RAGデータの分析画面です。サイドバーのラジオボタン（Chat / Knowledge Explorer）から切り替えてアクセスします。

> **アクセス制御：** ユーザーマスター（`users.json`）の `Allowed` で `"Knowledge Explorer": true` を設定すると利用可能になります。Adminグループのユーザーは常にアクセスできます。

画面は **Overall → Trend → Topic → Ask Agent** の4セクションを縦に並べた構成です（Collection/VectorDB の場合）。

### データソースの選択

ラジオボタンで **Collection（VectorDB）** / **Graph** / **PageIndex** を切り替えます。コレクション一覧は、選択中のエージェントの KNOWLEDGE および BOOK 設定に基づいてフィルタリングされます。PageIndex 選択時はツリー構造表示・ページ感度分析の専用画面になります。

> **Graph（ナレッジグラフ ブラウザ）：** GraphRAG の知識グラフ自体の**静的な状態**を眺めるための 2 タブ構成:
>
> - **概要・メンテ タブ**: 総ノード/エッジ数・型別分布・ドメイン別分布・最ハブノード top10・述語頻度 top20 のメトリクス群 + **データ品質**（孤立ノード / 型/ドメイン未指定 / 重複名候補 / 述語バリアント）+ **ノード / エッジ 編集**（`st.data_editor` で名前・型・ドメイン・エイリアス・**有効**（`active=Y/N` の論理削除フラグ）をインライン編集、**新規ノード追加 / 新規エッジ追加** フォーム、**削除済みも表示** チェックで復活対応）+ **Excel 一括更新**（全件ダウンロード → 手元で編集 → 全件アップロードで CRUD をまとめて適用。空 `id` 行 = 新規作成 / `active=N` = 論理削除 / Excel から消えた行 = 論理削除。Apply 前に「新規 N / 更新 M / 削除 K」のプレビューを表示）。編集は `save_graph_atomic` で原子的に `graph.json` に保存され、以降の検索は `filter_active` を通して `active=N` を除外
> - **Add graph**（ノード / エッジ 編集の中）: ノードとエッジをまとめて下書きして、**Save Graph** でまとめて保存する。それまで `graph.json` には書かない。表は3つ — **Edges**（subject / 型 / relation / object / 型 / props。props は `キー=値; キー=値`）、**Node props**（数値・日付・肩書きなど）、**Node settings**（型・別名・ドメイン、任意）。全体の **Domains / As of / Source ID** も指定できる（辺と属性の `domains` / `create_date`・`as_of` / `source_ids` になる）。編集に合わせて、**保存される内容の一覧**（新規 / 既存 / 辞書の別名で正式名に直したもの / 削除済みの復活 / 自己ループで捨てる辺）と、曖昧な述語・新しい述語・数値や日付だけのノード・2文字以下の別名の警告、**グラフコード**（Update RAG がグラフ列から読む `{"triples":[…],"node_props":[…]}`。コピーボタンつき、Notion に貼る形にもできる）を出す。保存は Update RAG の取り込みと同じ処理（辞書の正式名・lane STRUCTURED）。**Draft from text with LLM** で文章から下書きを作れる（グラフの `extractor_agent` に、既知のノード・述語・辞書の別名を渡す）。既存のノード・述語・`dictionary.json` も同じ所で見られる。ソースが変わって作り直されたグラフには残らないので、残すときはグラフコードを Notion のナレッジグラフ列などのソースに貼る
> - **ナレッジグラフ タブ**: ノード multiselect（複数選択可 / 空 = 全体）+ 周辺展開ホップ + ラベル上位 N ハブ + 型で色分け、を `st.form` にまとめて **「検索」ボタン押下時のみ** 画面更新（ウィジェット操作ごとの重い再描画を回避）。選択ノードのエゴネットワーク（BFS 走査エッジのみ = 「一覧に無い謎の線」を排除）を union で描画、選択ノードはスカイブルー環でハイライト、各ノードに `hover` すると隣接エッジがブルーで強調＆非ハブノードの label も表示。凡例は SVG の外に別 HTML チップで表示
>
> ターンごとの検索/生成オーバーレイ分析は Chat サイドバーの **Analytics Results - Knowledge Utility** 側に移動しました（下記）。

> **ペルソナ絞り込み：** サイドバーで Persona を選択している場合、そのペルソナの `define_code` を使い、各 KNOWLEDGE の **DATA単位 `FILTER`（`DEFINE_CODE.CODES` のマッピング）** に従ってチャンクを絞り込みます（実RAGと同一ロジック `_build_where_limitation`）。複数ペルソナ選択時は **和集合**（例: `user_name in [Reika, Mone]`）。DATA に `FILTER` が無い／ペルソナ未選択の場合は絞り込みなし（全件）。

> **解説エージェントのペルソナ：** Clustering / Trend / Topic の各解説で、選択した解説エージェントが `PERSONA_FILES` / `PERSONA_SOURCE` / `PERSONA_NOTION_DBS` のいずれかを持つ場合は **Persona セレクタ（任意・1つ選択）** が表示され、そのペルソナの人格で解説を生成します（`(none)` で未適用）。複数回実行すると履歴に「Agent・ペルソナ名 / エンジン」で記録され、ドロップダウンで切替表示できます。

すべての分析は **Total と RAG NAME ごと** に固定で表示されます。重い図（散布図・棒グラフ・ワードクラウド等）は分析実行時に一度だけ生成して画像化し、以降の再描画では再計算しません（操作性改善）。

> **未来日付の入力許容：** Knowledge Explorer 内のすべての日付入力（Overall の `Date From/To`、Trend/Topic の追加フィルタ Period、Topic の Bonus Period）は、`2099-12-31` までの**未来日も選択可能**です。`Highlight Period` / `Cluster Period` は `Date From～To` の内側に制約されるため、Date To を未来日に伸ばすと連動して未来日まで指定できます。

### 1. Overall

初期データ検索と散布図生成を統合したセクションです。

| 要素 | 説明 |
|------|------|
| フィルタ | カラムフィルタ（複数選択）、ワイルドカード（`*`）テキスト検索、日付範囲、Private除外 |
| 散布図オプション | 次元削減（PCA / t-SNE）、Color By、Marker By、Dot Size（Uniform / Newer=Larger / Highlight Period＝Date From～To 内でさらに指定した期間に該当するドットだけ大きく表示） |
| **Search & Plot** | 検索と散布図生成を1ボタンで実行。**散布図は Total＋RAG NAMEごと** を出力。表示順は **散布図 → データ一覧（座標はTotal基準）→ CSV** |
| Clustering | 検索で絞り込まれたデータに対し **Total のみ** でクラスタリング（K-Means / DBSCAN(eps自動推定) / 階層的）。`Cluster Period From/To` で Date From～To の範囲内にさらに期間を絞り込み可能。各 RAG NAME には **Total で定義したクラスター割当・色をそのまま適用**（RAG単位で再クラスタリングはしない）。RAG NAMEごとの散布図は横2列で配置 |
| Clustering解説 | まず Total で定義したクラスターの特徴を解説し、続いて各 RAG NAME がどのクラスターを含むかを踏まえて解説。解説エージェントとLLMエンジンを選択し複数回実行可能。**ドロップダウンで履歴から1件を選択表示**。表示中のバージョンがレポート出力対象 |

### 2. Trend（旧 時系列分析）

`create_date` が存在する場合に利用できます。**Total / 各RAG NAME** で固定表示します（View Mode 選択は廃止）。

- **追加フィルタ**: 期間 / RAG NAME / Collection（Overall の範囲内でさらに絞り込み。Topic とは独立）
- **期間単位**: 月（初期値）/ 四半期 / 年、TF-IDFキーワード抽出（名詞のみ、ストップワード除外）
- **Category Column**: 積み上げ棒グラフの内訳のみを変更
- **各グループ（Total / 各RAG NAME）の表示**: 構成推移（積み上げ棒グラフ）→ 期間別キーワード → ワードクラウド
- **ワードクラウド**: 横4列・均一サイズ、**Period の降順**で配置（Total にも表示）
- 期間情報（`create_date`）が無いRAGデータは、RAGデータ名と「時間情報なし」を表示
- **Trend解説**: 「トピック年表」は出力せず、全体の傾向と注目すべき変化を織り交ぜた **Wikipediaの概要説明のようなナラティブ文章**（Total と各RAG NAME）。今後のトピック推定は **箇条書き＋根拠付き**。専用テンプレート `Trend Analyst` を使用。エージェント/エンジン選択・複数回実行・ドロップダウンで履歴切替
- **解説の対象期間**（任意）: `Focus Period From/To` を指定すると、全体期間データを背景として **指定期間の特徴を中心に【概要】を語り**、【今後のトピック推定】は対象期間以降の見通しとして提示。未指定なら従来どおり全期間ベース＋今後のトピック推定

### 3. Topic（旧 感度分析）

クエリテキストに対し、どの知識チャンクが強く反応するかを分析します（クラスタリングは含みません）。**Total / 各RAG NAME** で固定表示します。

- **追加フィルタ**: 期間 / RAG NAME / Collection（Overall の範囲内、Trend とは別の独立フィルタ）
- **クエリ入力 / Top N / Date Bonus**: Date Bonus の対象期間は **フィルタの Period From/To とは別** に **Bonus Period From/To** で指定
- **総合チャート**: 横軸 **Period**（初期値 month）。件数（棒）＋類似スコアの合計・平均・最大（折れ線）を二軸で、Total / 各RAG NAME ごとに表示
- **散布図**: Total / 各RAG NAME それぞれを母集団（灰色）とし、その中で選択されたものをスコア濃淡で表示
- **データ一覧**: 散布図上の X1/X2 座標付き
- **Topic解説**: 入力に反応しそうな知識の特徴・傾向を、Total と各RAG NAME それぞれで分かりやすく語る内容。エージェント/エンジン選択・複数回実行・ドロップダウンで履歴切替

### 4. Ask Agent

チャットと同じパイプライン（DigiMatsuExecute）を使用してエージェントに質問できます。Overall/Trend/Topic の表示中の解説が文脈として渡されます。

| 項目 | 説明 |
|------|------|
| Web Search | Web検索の有効化 |
| Private Mode | Privateデータの除外 |
| Thinking Mode | AI思考モード |
| Books | Book参照の有効化 |
| 会話履歴 | セッション内で会話履歴を保持 |
| Detail Information | 実行詳細情報の表示 |
| Analytics Results | 知識活用分析・エージェント比較 |

### PageIndex

データソースで **PageIndex** を選ぶと、Book（ページ単位の文書）を目次から確かめる専用の画面になります。ベクトルを持たないので、散布図やクラスターの代わりに、ページの木の表示とページ選択のシミュレーションがあります。画面は上から次の順に並びます。

- **Page Tree / Page Content** — 左にカテゴリーごとのページの木、右に選んだページの本文を表示します。本文の上にはカテゴリー・タイムスタンプ・タグが出ます。
- **Data List** — 全ページの ID・タイトル・サマリー・タグ・カテゴリーの一覧です。
- **Page Sensitivity** — 質問文と選ぶページの上限（Max Pages。1〜10、既定 5）を入れて **Analyze** を押すと、チャットで PageIndex を検索するときの既定のエージェント（`agent_55PageIndexSearch.json`）がページを選びます。選ばれたページは木に `▶` が付き、下に一覧が出ます。Book の `SUPPORT_AGENT` で別のエージェントにしている場合は、チャットでの選ばれ方と違うことがあります。
- **Ask Agent** — ページの一覧（ID・タイトル・カテゴリー・サマリー）と、実行していれば Page Sensitivity の結果を文脈にして、エージェントに質問できます。

LLM はページの**タイトル・サマリー・タグだけ**を見てページを選びます（本文は読みません）。引かれてほしいページが選ばれないときは、まずサマリーとタグを見直してください。

### エクスポート・レポート

**Generate Report** ボタンで分析セッションを保存し、グラフ埋め込みの `.md` ファイルをダウンロードできます。各セクションの解説は、**ドロップダウンで表示中のバージョン**がそのまま出力されます。

- **Collection の場合**に入るもの: 対象データと件数、Overall の散布図とクラスタリング、Trend の棒グラフとワードクラウド、Topic のグラフと散布図、それぞれの解説、表示中の Ask Agent の回答。まだ実行していないセクションは入りません。
- **PageIndex の場合**に入るもの: ページの木（カテゴリーごとの ID・タイトル・サマリー）、Page Sensitivity の質問と選ばれたページ、Ask Agent の質問と回答の履歴。
- 画像は `.md` の中に埋め込むので、ファイル1つで持ち運べます（そのぶんファイルは大きくなります）。
- 同じ内容は、保存した分析セッションのフォルダにも `report.md` として残ります。

### セッション管理

| 項目 | 説明 |
|------|------|
| 保存先 | `user/common/analytics/knowledge_explorer/analyticsYYYYMMDD_HHMMSS/` |
| 状態保存 | pickle形式で全状態を保存 |
| 読み込み | サイドバーのセッション一覧から選択して復元 |

- 分析セッションが保存されるのは **Generate Report** を押したときだけです。フォルダには `meta.json`（対象のデータと作成日時）・`state.pkl`（画面の状態一式）・`report.md` が入ります。
- サイドバーには、新しい順に最近の10件が「作成日 対象データ」の形で並びます。押すと、分析をやり直さずに（LLM も呼ばずに）保存した時点の結果と解説に戻ります。データソースを選び直す必要はありません。
- 画面からは削除できません。要らなくなったものはフォルダごと消してください。

---

## User Memory Explorer

ユーザーメモリ（Persona/Nowaday/History）を「ユーザー理解」の観点で分析する画面です。サイドバーのラジオボタン（Chat / Knowledge Explorer / **User Memory Explorer** / Scheduler）から切り替えます。バックエンドは `DigiM_UserMemoryExplorer.py`。

> **アクセス制御：** `users.json` の `Allowed["User Memory Explorer"]` が `true` のユーザーのみ利用可（既定 `false`）。Adminグループは常時アクセス可。`User Memory`（メモリ保存権限）とは独立した権限です。

左から **「マイメモリ」「ユーザー理解(個人)」「グループ理解」** の3タブ構成。「ユーザー理解(個人)」「グループ理解」は読み取り専用の分析＋対話（`Clear Dialogue` で対話履歴クリア）— 個人タブは**ユーザーメモリ＋LLM単体**の Chat with this User Twin、グループタブは集団のシステムプロンプト（LLM生成・手動修正可）＋統計ブロック＋LLM単体の Chat with this Group Twin。「マイメモリ」はログインユーザー自身のメモリの確認・修正。

**マイメモリ（自分のメモリのみ）** — `Allowed["User Memory Explorer"]` があれば自分の3層を編集可（他ユーザーは編集不可）:
- Persona: role / summary_text / 各リスト項目（label上書き + status approved/pending/deleted）/ Big5（score 0-1 + status）
  - **Summary 下書き再生成**: `merge_persona(..., save=False)` で最新Nowadayを使い summary_text の下書きを再生成し、テキストエリアに反映。**「Persona を保存」を押さない限り保存されません**
- Nowaday: スナップショット選択（period @ 生成時刻、最新が上）→ summary_text / 継続・新規・減退・変化（1行1項目）/ 基本8感情強度 / 二次感情
  - **新規スナップショット生成**: 期間モード（`YYYY-MM` / `since_YYYY-MM-DD` / `rolling_<N>d` / `all`）を選び **新規スナップショットを追加**生成（既存スナップショットは上書きしない＝履歴方式）
- History: セッション選択 → topic / excerpt / 感情 / confidence / active（オフで一覧・コンテキストから除外）
- 各層の Save ボタンで該当レコードのみ `DigiM_UserMemory.upsert`（キー項目は保持）

**ユーザー理解(個人)** — ユーザーを1人選択し:
- Persona: 役割・要約・Big5レーダー＋右に「特性／スコア」表（status非表示）・要レビュー(pending)項目
- **Persona 6属性のツリーマップ＋データテーブル**: `expertise / recurring_interests / values_principles / constraints / communication_style / avoid_topics` を、ツリーマップ（行=種別 / 面積=confidence比率 / 色=種別）と、データテーブル（種別=色付き / confidence=進捗バー / status=色付き）で可視化。**Statusフィルタ**（既定 approved+pending）で絞り込み可
- Nowaday: **スナップショット選択（period @ 生成時刻、最新が上）**→ 期間要約・基本感情レーダー＋右に「感情／スコア」表・二次感情・継続/新規/減退/変化
- History 感情トラジェクトリ: 期間指定（既定=現在日〜過去1ヶ月）でセッションごとのプルチック感情を日付で積み上げ + セッション別ログ
- **このユーザーと特定エージェントの関係性（ボタン起動）**: エージェントを選択し「分析を実行」で対話履歴をスキャン、結果をキャッシュして7パネル表示。
  - **① 基本サマリ**（KPI 5枚）: セッション数 / ターン数 / 総文字数 / 平均ターン/Sess / 最終対話日
  - **② 活動推移**: **期間 (From-To)** ＋ **単位（月/週/日）** を指定。棒(セッション数)＋折線(ターン数) の二軸
  - **③ コミュニケーション特徴**: 平均 質問字数/応答字数/比 ＋ **seq単位**の 質問字数×応答字数 散布図（色=月）
  - **④ 感情のトーン**: `history.emotions` 集計の基本感情レーダー（最大値で正規化）＋二次感情上位（導出方法を caption に明記）
  - **⑤ 相性スコア（6軸レーダー）**: 継続性 / 頻度 / 集中度 / 充実度 / 能動性 / 知識活用 ＋自動「関係性ラベル」（例: "長期関係 / 高頻度 / テーマ集中型 / 詳細応答 / 知識依存高"）
  - **⑥ テーマの重なり**: `axis_tags.interests/values/constraints` の Top10 を3列表示
  - **⑦ Knowledge参照（散布図＋一覧）**: 散布図（X=平均 similarity_Q / Y=平均 knowledge_utility(sQ−sA) / 色=カテゴリ／`category_map.json`連動 / サイズ=参照回数）と、一覧（Bucket / Title / Category / CreateDate / 参照回数 / 知識活用性{合計・平均・中央値・最大・最小・分散}）
- **Chat with this User Twin**: 選択ユーザーの記憶だけを持つAI（=デジタルツイン）と対話。エージェントは選ばず**サイドバー選択中エージェントのLLMエンジンのみ**選択。Persona/Nowaday/History をユーザーメモリ注入方式（Historyは質問キーワードでスコアリング）で合成した文脈＋LLM単体のみで応答（サイドバーのエージェント人格・知識・システムプロンプトは不使用）。AIはユーザー名で本人として振る舞う

**グループ理解** — 対象ユーザーを multiselect で選択（既定=全員、絞り込み条件なし）:
- Persona: Big5レーダー（最大/平均/最小の3系列）＋ max/mean/min 表、Personaワードクラウド、クラスタリング（クラスタ数指定 → 埋め込み→PCA→K-Means、表=ユーザー/クラスタ/座標/Big5）＋クラスタ解説（Knowledge Explorer同様）
- Nowaday: 基本8感情レーダー（最大/平均/最小）＋表、二次感情ランキング（合計）、サマリー/継続/新規/減退/変化の5ワードクラウド、クラスタリング＋クラスタ解説
- History 感情トラジェクトリ（合計）: 対象ユーザー全Historyのプルチック感情を合計カウントしてバー表示
- **Chat with this Group Twin**: 対象集団のPersona/NowadayからシステムプロンプトをLLM生成（手動修正可）＋Big5/基本感情平均・二次感情Top5の統計ブロック付与。サイドバー選択中エージェントのLLMエンジンのみ選択しLLM単体で対話

**Export Report / 保存セッション**（Knowledge Explorerと同じ仕組み）:
- **Generate Report** ボタン: 3タブの現在状態（深掘り＋User Twin対話、グループ理解＋Group Twin対話）を Markdown に集約し、`user/common/analytics/user_memory_explorer/analyticsYYYYMMDD_HHMMSS/` に `meta.json` / `state.pkl` / `report.md` として保存
- **Download (.md)**: 生成済みレポートをダウンロード
- **サイドバー**: User Memory Explorer 表示中、保存セッション一覧（最新10件）から復元可

| 項目 | 説明 |
|------|------|
| 集団プロファイル | 個人サマリの羅列ではなく Big5平均・感情平均・関心トップN・代表History抜粋を合成（文字数上限あり） |
| 保存先 | `user/common/analytics/user_memory_explorer/analyticsYYYYMMDD_HHMMSS/` |
| 状態保存 | pickle形式で分析キャッシュ・選択・対話履歴を保存。`report.md` も同時出力 |
| データソース | `DigiM_UserMemory.load_all` の3層。整形は `DigiM_UserMemoryBuilder` を再利用 |

---

## Performance Explorer

サイドバーの **Performance Explorer** から、蓄積した会話を横断分析します。画面上部で **User**（利用者側）と **Agent**（エージェント側）のセクションを切り替えます。`Allowed["Performance Explorer"]` が `true` のユーザーのみ利用可（改名前のキー `Allowed["Agent Performance Explorer"]` も読みます）。

- **User** — 期間・グループ／ユーザー・エージェントを指定し、「ユーザー入力 → 対応するエージェントの回答 → 活用された知識」の順に分析します。バックエンドは `DigiM_PerformanceExplorer.py`。
- **Agent** — **Summary**（期間とエージェントを指定し、出力傾向・Habit・知識・SKILL・サポートエージェント・フィードバックの兆候を比べる。下の「Agent セクションの Summary」）と、**Knowledge map**（エージェント1体の累積パフォーマンス。バックエンドは `DigiM_AgentPerformanceExplorer.py`）を切り替えます。この章の「データソース」「Tab 1」「Tab 2」は Knowledge map の説明です。
- **Private Mode** — どのビューの条件にもあり、既定は ON です。チャットの Private Mode と同じく、private の印が付いたナレッジのチャンク（Vector の Knowledge / Book）を分析から外します。外すのは参照（ランキング・Knowledge Utility・RAG の集計・Achievement の KU）と知識の地図の点で、外した件数は結果の見出しに出ます。Graph と PageIndex には private の印が無いのでそのまま残ります。今は無いコレクションの参照は確かめられないので残し、その名前を表示します。User / Summary は Run analysis のときの設定で決まり、Save Analytics で保存した分析にも残ります（この設定より前に保存した分析は private を含みます）。
- **分析の保存と HTML** — どのビューでも、分析結果の上にある **Save Analytics** を押すと、そのビューの結果と条件（期間・絞り込み・Top N など）を分析セッションとして `user/common/analytics/performance_explorer/` に保存し、同時にそのとき表示している内容（全タブ・エクスパンダの中身、表、グラフ、ワードクラウド、LLM の説明、選んでいるクラスタやテーマ）を1つの HTML にまとめます。Knowledge Explorer などと同じく、保存した分析はサイドバーに最近の10件が並び、押すと読み込み、**Del** で削除できます。読み込むと条件も戻り、保存した HTML をそのまま **Download HTML** でダウンロードできます。表示を変えたら Save Analytics を押し直してください。その分析で開いた小画面（Example / Knowledge Reference）は、HTML の最後に開いた順で1件ずつ折りたたんで付きます（全行分は入れません。1件約1MBで、全部作ると保存に10分以上かかるため）。表と文章はオフラインでも読めますが、グラフは開いたときに cdn.jsdelivr.net から Vega のライブラリを読み込みます。記録は `DigiM_PEReport.py` が行い、ボタンを押した回の再描画でだけ動きます。

#### User セクションの対象データ

PostgreSQL の分析データ退避テーブル（`digim_sessions_archive` / `digim_dialogs_archive` / `digim_references_archive`）だけを読みます。JSON で保存しているセッションは、ミラーへエクスポートされ **History Retention → Backup Now** で退避テーブルに入るまで対象になりません。

- **期間は時刻まで指定**でき、`TIMEZONE`（既定 `Asia/Tokyo`）で解釈します。履歴のタイムスタンプはサーバーのローカル時計で保存されているので、読み込み時に換算しています。
- **1ターン＝ユーザー入力1回**。チェーンやペルソナ並列で1つの入力に複数の回答が付く場合、入力は先頭の回答行のもの、回答はそのターンの全行です。PUSH・SKILL・TOOL の行と、削除済み（`flg = 'N'`）の行は除きます。
- **分析するのは利用者が入力した文面だけです**。スケジュールされたジョブが起動したターン（入力はジョブに登録された文面）と、システムのサービス（Scheduler / Benchmark / SupportEval）のセッションは外します。BEFORE の SKILL が入力に差し込んだブロック（Web 検索結果など）は取り除きます。外した件数は条件の下に表示されます。
- **グループは、バックアップ時にセッションへ記録したもの（`digim_sessions_archive.user_groups`）を使います**。記録がまだ無いセッションは、分析時にユーザーマスタ（`users` の `Group`）から引きます。複数グループに属するユーザーのターンは、それぞれのグループに数えます。どちらにも無いユーザーは `(no group)` です。
- **分析軸**（Group / User）と、グループ・ユーザー・エージェントの絞り込み（いずれも複数選択）を決めて **Run analysis** を押します。結果は次に Run analysis を押すまで保持されます。

#### User セクションの4つのタブ

| タブ | 内容 | LLM |
|---|---|---|
| **1. Usage** | 曜日×時間帯のヒートマップ（全体とグループ／ユーザーごと。各マスにターン数）、期間ごとのターン数の**グループ別積み上げ棒グラフ**（表示するグループを選べます）、グループ／ユーザー別の集計（ターン・セッション・利用日数・入力と回答の文字数・回答までの秒数・トークン・参照数）と最後に **Total** 行 | 使わない |
| **2. Interests / Topics** | ユーザー入力のキーワードランキング（表示数は既定30）を**全体とグループ／ユーザーごと**に表示。件数・割合・利用者数・**最も多かった時期**・推移に加えて、そのキーワードを含む入力への**エージェント回答のキーワード Top N**（`キーワード:件数(シェア%)`）を1列に並べます。各表の下にユーザー入力のワードクラウド。行を選んで **Example** を押すと、ピーク時期の入力のうち回答がそのキーワードの回答キーワードを最も多く含むもの1件と、その回答の Knowledge Utility を小画面で表示します | **Explain Topics** を押したときだけ |
| **3. Diversity / Homogeneity** | ユーザー入力（入力ベクトル）のクラスター分析。散布図は**色＝クラスター**で、全体→グループ／ユーザーごとの順に縦に並べます（座標は全体と同じ）。各散布図の下に、クラスターごとの分離度（シルエット係数の平均）・入力数・大きさ（重心から最も遠い入力までの距離）・密度（クラスター内平方和）・入力のキーワード Top N・回答のキーワード Top N。行を選んで **Knowledge Reference**（そのクラスターの回答が参照した知識を Knowledge / Book ごとに）や **Example**（重心に最も近い入力とその回答、その Knowledge Utility）を小画面で表示。エクスパンダにグループごとのクラスター分布 | **Explain Diversity** を押したときだけ |
| **4. Achievement** | 設定したお題（複数可）に対する達成度を LLM が 0〜100 で採点。スコア帯の分布、グループ／ユーザーのランキング、スコア帯ごとの回答のキーワードと、**Knowledge / Book ごとの Knowledge Utility** | **Score** を押したとき |

- **キーワード**は MeCab で抜いた複合名詞です（LLM は使いません）。`Exclude words` で「作成」「文章」のような指示語を外せます。回答側のキーワードは、件数に「全回答の中での珍しさ」を掛けたスコアで並べるので、どの回答にも出る語は上に来ません。
- **クラスター分析**は入力ベクトル（`query_vec`）の先頭256次元で K-means（2〜10個）を行います。ベクトルは、ターンの実行時に計算して保存したもの（入力は検索用、回答は Knowledge Utility 用）をエクスポートがミラーへ取り込むので、**新しいターンは追加の埋め込みなしで対象になります**。それ以前のターン（入力ベクトルを保存し始めた 2026-08-29 より前、回答ベクトルは今回の更新より前）は一度も埋め込まれていないため、必要なら画面の **Embed these N rows once** で一度だけ埋めます（埋め込み API を呼び、退避テーブルに保存します）。回答ベクトルの無い回答は `Answer spread` が空になるだけで、クラスター分析には影響しません。
- **多様性の指標**: `Evenness`（クラスターへの散らばり。1＝均等、0＝1つに集中）、`Input spread`（入力同士の平均コサイン距離）、`Distance from all`（全体のクラスター構成との差）。件数の少ないグループは同質に見えやすいので、件数と併せて読みます。
- **回答の一貫性**: `Answer / input`（回答のばらつき ÷ 入力のばらつき）。1 を超えるクラスターは、似た入力に対して回答がばらついています。
- **クラスター名**は **Explain Diversity** の解説の冒頭で LLM が付けます（Knowledge Explorer と同じ方式）。付くまでは `C1` などの番号で、付いた後は凡例と表が `C1 名前` になります。もう一度クラスタリングすると番号に戻ります。
- **クラスターの指標**は K-means が使った空間（単位ベクトルのユークリッド距離）で測ります。グループ／ユーザーの表は、全体のクラスターのまま、そのグループの入力だけで集計した値です。
- **Knowledge Utility（Knowledge / Book ごと）**: Chat の Analytics Results - Knowledge Utility と同じく、参照回数の多い知識の Top 20 の一覧、参照された場所が分かる図（Graph はナレッジグラフ、Vector はコレクション全体の散布図を、参照の多さとカテゴリー（`category_map` のグループと色）で色分けして左右に同じ大きさで並べたもの、PageIndex は目次）、知識活用度の累計（Top 20 の順に Q と A を並べ、続けて活用度の累計で Top 20 に入るのに参照回数では入らない知識を活用度の大きい順）を出します。Graph の参照には距離が無いので累計の棒グラフはありません。
- 表の行のボタンは、`st.dataframe` が表の中にボタンを置けないため、**行を選んでから表の下のボタンを押す**形です。開いた小画面は Save Analytics のとき HTML の最後に付きます。
- **知識活用度**は Chat の Analytics Results - Knowledge Utility（Norm(All)）と同じ値を回答ごとに計算して合計したものです。0 より上は回答がその知識に近づいたこと、下は「検索されたが回答は離れた」ことを示します。Graph の参照には活用度が無いので、参照回数だけを出します。
- **達成度の採点単位**は Session（期間内のそのセッションのユーザー入力をまとめて採点。既定）か Input（入力1件ごと）です。対象が `Max scored per theme` を超えるときは、お題にベクトルが近い順に絞ります。採点結果は `digim_pe_scores` に保存され、**同じお題・同じ内容・同じモデルは二度採点しません**。お題の初期値は `setting.yaml` の `PERFORMANCE_EXPLORER_THEMES`（文字列のリスト。`{NAME, CRITERIA}` で達成の基準も書けます）です。
- 解説と採点のプロンプトは `prompt_templates.json` の `Topic Analyst PE` / `Diversity Analyst PE` / `Achievement Scorer PE` です。使うエージェントとエンジンは画面で選べます。

#### Agent セクションの Summary

期間（時刻まで）とエージェント（複数選択）を指定して **Run analysis** を押します。User セクションと同じ退避テーブルを、回答したエージェントの側から集計します。LLM は使いません。

| タブ | 内容 |
|---|---|
| **1. Output** | エージェント別の回答数・ターン・セッション・利用者、回答の長さ、回答までの秒数、メイン LLM の秒数、トークン、1回答あたりの参照数、使ったモデル。期間ごとの推移、モデル別の比較、回答のワードクラウドとキーワード Top N |
| **2. Habit** | 起動したプラクティスの回数・割合と推移。Thinking エージェントが選んだ Habit の内訳（ここに出ないプラクティスは、コマンドや固定設定で起動したもの） |
| **3. Knowledge** | 知識ベース別（Book を含む）の参照回数・知識の種類数・参照した回答の割合・知識活用度。続いて、**エージェントに設定されている Knowledge、Book の順に、それぞれ**よく使われた知識の Top N、質問との距離と回答との距離の棒グラフ、コレクション全体の散布図（Analytics Results - Knowledge Utility と同じ配置で、参照された知識を強調）。Thinking が選んだ Book |
| **4. Skill** | SKILL ごとの起動回数、実行時間、SKILL 自身が消費したトークン、エラー、適用されなかった回数。後から書き換えられた回答 |
| **5. Support agents** | サポートエージェントとモデルごとの起動回数・実行時間・トークン。1回答あたりの秒数の内訳（Thinking・RAG クエリ生成・メタ検索・Web 検索・ダイジェスト・メイン LLM） |
| **6. Feedback signals** | 削除された回答、メモリから除外された回答、書き換えられた回答の数と割合。直前とほぼ同じ入力が続いた割合（Compute を押すと入力ベクトルを比べます） |

- **SKILL・サポートエージェント・書き換えの記録は `digim_steps`（退避側は `digim_steps_archive`）から読みます**。履歴が残っているセッションの分しか無いので、画面上部の `Answers with step data` で対象の件数を確かめてください。SKILL の実行時間は今回の更新以降のターンから記録されます。
- **退避テーブルがミラーより古いときは、画面の上部に不足している件数と「Copy to the archive now」ボタンが出ます**。押すと History Retention の Backup Now と同じ複製を行います（削除はしません）。ターン完了時のエクスポートは、そのセッションの分を退避テーブルにも写すので、通常はこの表示は出ません。
- **フィードバックは書かれる件数が少なすぎるため、利用者が回答に対して取った行動で代用しています**。「ほぼ同じ入力が続いた割合」は、既定のしきい値（類似度 0.93）でも、同じ指示文を内容だけ変えて繰り返す使い方を拾います。割合を不満と読む前に、Show examples で実例を確かめてください。
- 秒数の内訳は、クエリ生成とメタ検索が並列に走るため、合計が利用者の待ち時間を超えることがあります。ダイジェストは回答を表示した後に走ります。

### データソース (PG → ライブ → アーカイブの優先順)

| # | ソース | 用途 |
|---|------|------|
| 1 | **PostgreSQL** (`digim_dialogs / digim_references / digim_sessions`) | ターン完了ごとの自動エクスポートで投入される Warehouse（取りこぼしは Retry Pending Exports）。インデックス付きで高速 |
| 2 | **ライブ session フォルダ** (`user/session2*/chat_memory.json`) | まだ Export DB していないセッション |
| 3 | **アーカイブ ZIP** (`user/archive/sessions_archive_*.zip`) | History Retention の Purge / Backup / Prune が作成した ZIP（PostgreSQL のセッションも `chat_memory.json` として同梱。Prune の ZIP は消したターンだけ） |

session_id でユニオン de-dup (PG 優先)。ライブと ZIP の間はターン単位で重複を除くので、Prune でライブから消えたターンは ZIP から読みます。これにより、すでに archive で圧縮済みのセッション・ライブのセッション・まだ Export していないセッション全部を横断集計できます。

### Tab 1: Overview

エージェント（会話履歴のあるもの。既定はサイドバーで選んでいるエージェント）と期間（日付単位。既定は1年前から今日まで）を選んで **Run analysis** を押すと、Overview と Knowledge / Book Utilization の2つのタブが出ます。Overview は、そのエージェントがどれだけ使われたかの規模を見るタブで、次の項目を表示します。

| 項目 | 数え方 |
|---|---|
| Sessions | そのエージェントの回答があるセッションの数 |
| Turns | そのエージェントの回答の数。チェーンやペルソナ並列で1つの入力に複数回答したときは、回答の数だけ数えます |
| Users | そのエージェントを使ったユーザー（`user_id`）の数 |
| Total chars | 入力と回答の文字数の合計 |
| Avg turns / session | Turns ÷ Sessions（小数1桁） |
| Period (data) | 実際に回答があった最初と最後の日付（指定した期間ではありません） |
| Monthly activity | 月ごとの回答数の棒グラフ |
| Top users | 回答数の多いユーザーの上位20人 |

- 削除した（`flg = 'N'`）回答も数えます。
- 日付と月は、履歴に保存した時刻のまま区切ります。保存時刻はサーバーのローカル時計（Docker の既定は UTC）なので、日本時間の月初の数時間分は前の月に入ります。

### Tab 2: Knowledge / Book Utilization

各 KNOWLEDGE / BOOK / PageIndex の **累積参照状況** を可視化:

- **Per-RAG サマリ表**: Unique chunks / Total refs / Σ utility / Max utility
- **Value 選択ラジオ**: `count` / `Σ similarity_Q` / `Σ similarity_A` / `Σ utility`
- **散布図 (Vector RAG)**: コレクション全チャンクを灰色で背景表示、参照されたチャンクを色付きでオーバーレイ
  - **カラー**: 選択した Value の **符号** で決まる — 🔵 ブルー (正) / 🔴 レッド (負) / ⚫ グレー (ゼロ)
  - **サイズ**: `|value|` で動的スケール (デフォルト)、**Uniform size** チェックで全ドット均等サイズに切替
- **Page Tree (PageIndex RAG)**: Knowledge Explorer の PageIndex 表示と同じ形式。参照されたページを **ブルー** で `>>>` マーカー + `(N refs)` サフィックス、未参照ページはグレー
- **Top チャンクテーブル**: `by ref_count` / `by Σ knowledge_utility` の上位10件

### Chat の Analytics Results との連携

Chat タブの「**Analytics Results - Knowledge Utility**」ボタンも、引用RAGに **PageIndex が含まれていれば Page Tree** をその位置で描画 (参照ページを青、件数表示)。同じツリー描画ヘルパー `_render_ape_pageindex_tree` を共有しています。

Knowledge Utility 散布図の **「全体集合」** ドット (背景の灰色) は、そのターンを動かしたペルソナの `define_code` で **Chroma `where` フィルタを適用** した結果が対象。ペルソナごとに見えていた知識空間に絞り込まれた状態で、参照されたチャンクのハイライト位置を読めるようになっています。

**全DBスコアサマリ（expander 冒頭）**: Vector / Graph の両方について、KNOWLEDGE + BOOK の宣言順に 1 行で総括:
- **Vector**: 既存の `similarity_utility` (`similarity_Q - similarity_A` 系のスコア)
- **Graph**: 後述の **関係ごとの活用度** の活用率（判定できた注入関係のうち、回答に使ったものの割合）。関係ごとの活用度が入る前に分析したターンと、判定できる関係が無いターンは N/A

**`{title}_KUtilRanking.txt` は Vector-only**: `analytics_knowledge` が書き出すランキングファイル（Insight Analytics でも同じ関数を使用）は、`DB=Graph` の行を除外した Vector 参照だけを扱います。Graph は `similarity_Q/A` を持たない（ハードコード0）ため混ぜるとランキング先頭がゼロで埋まるため、[DigiM_VAnalytics.py:496-502](DigiM_VAnalytics.py#L496-L502) でフィルタしています。Graph は下記の Recall と関係ごとの活用度で別トラックとして評価してください。

**Graph refs が含まれる場合の追加表示（ターン依存の GraphRAG 分析）：** ボタン押下時に、そのターンの `knowledge_rag` refs から `'DB': 'Graph'` の refs を検出すると、Vector 用の散布図に加えて **Graph 用の統合ビュー**を同じ expander 内に描画:

- **スコア行**: `① ノードRecall = X (a/b) ＋ ② エッジRecall = Y (c/d) = ③ 統合スコア = Z` を per-RAG で表示。① / ② は「出力に含まれるノード/エッジのうち、検索で抽出されていた割合」の Recall。③ は ① と ② の**和**（一方が N/A の場合は 0 として合算）
- **統合ビュー SVG**（従来の検索/生成の2枚を統合、[DigiM_GraphUtility.render_unified_svg](DigiM_GraphUtility.py)）:
  - スカイブルー = 出力に使用（高頻度）/ ブルー = 出力に使用（低頻度）
  - **半透明ブルー (opacity=0.5) = 出力で未使用（検索で抽出のみ）** ← 新規状態
  - 赤 = 出力にあるが未検索（カバレッジギャップ） / グレー = 未使用
  - **シード** はグラフ上のラベルに**アンダーライン**、グラフ下に横一列チップで列挙
- **📥 PNG ダウンロード** ボタン（グラフの下）— matplotlib で同じ配色を PNG bytes として書き出し
- **関係ごとの活用度（質問と回答の比較）**（グラフの下）: そのターンで実際に注入した関係（参照ログの `ID` と `relation`）を1本ずつ判定し、x = 質問の文のうち最も近いものとの cos、y = 回答の文のうち最も近いものとの cos の散布図で示す（[DigiM_Graph.analyze_edge_utility](DigiM_Graph.py)）。対角線より上は「質問より回答に近い」関係
  - **使用**: 話し手以外の端点のノード名が回答に出ている。回答の15%以上に現れる一般的な語（「AI」「仕事」など）は、回答の文との cos が 0.45 以上のときだけ数える。端点が質問に無いものは「質問に無い」として色を分ける
  - **言い換えの候補**: 名前は出ていないが、cos 0.50 以上の文が回答にある（活用率には数えない）
  - **関係の活用率** = 使用 ÷ 判定した関係。両端が話し手（`SELF_NODES`）の関係は判定から除く。参考として、注入した関係全体を1つの文章として測った cos（Q / A / Δ）も並べる。全体を1つで測ると、関係が数十本あるうちの数本しか使われないため値がほとんど動かない
  - 費用は埋め込み1回（関係の文はプロセス内でキャッシュ）で、LLM は呼ばない。判定の一覧は「Scored relations」エクスパンダ。閾値は 2026-11 の実ターン20件で決めた暫定値（`DigiM_Graph.EU_*`）
- **HTML ノード / エッジ一覧**（それぞれエクスパンダに格納）: エンティティ名 / エッジ text を状態カラー + 太字で色分け（シードはアンダーライン付き）
- 分析は `DigiM_Graph.analyze_graph_usage(query, response, rag)` によりセッションログの (クエリ, 応答) から**オンデマンド再計算** — 実行時の記録は不要。link_output は node.name / node.aliases / dictionary.json aliases を **完全一致サブストリング**で拾う軽量 lexical マッチのため、応答の表記揺れ（例: 「松本」→ ノード名「松本敬史」）を拾うには `dictionary.json` の `aliases` または各ノードの `aliases` フィールド（概要・メンテ タブの編集で追加可）を充実させます

**エージェント JSON の KNOWLEDGE 定義順で表示**: Vector / Graph の両セクションとも、そのターンを動かしたエージェントの `KNOWLEDGE` 配列（+ `BOOK`）の並び順でレンダリングされます（アルファベット順ではなく）。

**Insight Analytics との統合**: [VAnalyticsArticle.py `analytics_insights`](VAnalyticsArticle.py) も同じ Graph 分析パイプラインを使用し、`_Graph_unified.svg` / `_Graph_unified.png` / `_Graph_relation_utility.svg` / `_Graph_relation_utility.png`（関係ごとの活用度。凡例と集計を画像内に描く。注入した関係はページの「リファレンス」欄の Graph 参照から取り、無ければ入力だけから取得を再現して推定）/ `_Graph_SeedTrace.txt` を `user/common/analytics/insight/` に書き出します。加えて Graph 側のスコアは Notion **知識活用性** フィールドに `{"kind": "Graph", "score": "relation_utilization", "relation_utilization": <float>, "relations_used": ..., "relations_judged": ..., "relations_novel": ..., "paraphrase_candidates": ..., "recall": ..., "node_recall": ..., ...}` の形で merge（Vector の `similarity_utility` と同一 dict に共存）。見出しのスコアは `score` が指すキー（関係の活用率）で、Recall は参考値として残す。Monthly Analytics (`VAnalyticsMonthlyInsight`) は Graph のエントリから `relation_utilization` を集計に組み込み、これを持たない以前のページ（見出しが Recall で尺度が違う）は空欄（NaN）として集計から外します。以前のページを集計に入れたい場合は、そのページの分析をやり直します。回答には「考察_Draft」（空なら「考察_確定版」）を使います。リファレンスはドラフトを作ったターンのもので、確定版は手で書き直されてグラフのノード名を1つも含まないことがあるためです（その場合、関係が全部「未使用」、統合ビューが全部灰色になっていました）。統合ビューの「取得済み」も、取得をやり直さず、リファレンスの Graph 参照（そのターンで実際に注入した関係）で描きます。ラベルは色の付いた部分だけに付けます。

---

## Chat タブのその他の機能

チャット画面には、質問して回答を読むほかに、回答がなぜそうなったかを確かめる機能と、続けて使うための補助の機能があります。この章では次のものを説明します。

- **Detail Information** — 各ターンの下にあり、LLM に渡した入力・トークン・使った SKILL を確かめる
- **セッションサマリー** — 利用者が決めた書式でセッションの状態をまとめ続け、次のターンのプロンプトに入れる
- **Compare Agent の除外** — 特定の Knowledge / Book を外して同じ質問をやり直し、回答の変化を比べる
- **下書きモード** — 実行中でも次のメッセージを書いておき、終わってから送る
- **Activate Sessions** — 非表示にしたセッションをサイドバーに戻す
- **フィードバック** — 回答へのコメントを、ユーザー・エージェント・ペルソナと一緒に CSV / Notion に保存する

回答が知識をどれだけ使ったかの分析（Analytics Results の Knowledge Utility）は「Performance Explorer」章の「Chat の Analytics Results との連携」で、質問をまとめて流して評価する機能は次章「Batch Test」で説明しています。

### Detail Information タブ構成

Chat の各ターン下部の「**Detail Information**」エクスパンダは4つのタブで構成:

1. **LLM Input** — LLM に投入された入力一式を可視化
   - **System Prompt**: ペルソナoverride 反映済みで再構築
   - **Conversation Memories Loaded**: 実際に履歴から拾った会話メモリ
   - **Session Summary (context block)**: セッションサマリーが有効な場合、注入された文脈ブロックを表示 ([セッションサマリー](#セッションサマリーユーザー定義のセッション状態文書) を参照)
   - **Final Assembled Prompt**: User メッセージとして組み立てられた最終プロンプト全体 (改行保持、`<pre>` 表示で全文閲覧)
   - **Components Breakdown**: User Memory / RAG / Prompt Template Code / Situation / Web Context / AgentSearch / FunctionSearch の内訳
2. **Token Usage** — モデル別トークン消費表
   - **Main LLM / Thinking / RAG Query Gen / Meta Search / Dialog Digest** は実トークン値
   - **SKILL[BEFORE]:<名前> / SKILL[AFTER]:<名前>** — SKILL が自分で呼んだ支援エージェントの実トークン値。`Note` に MERGE（context / replace / append …）が出ます。実行順に並び、BEFORE は Main LLM の上、AFTER は末尾。LLM を呼ばない SKILL（履歴操作など）は行を作りません
   - **Web Search / Embedding** は `dmu.count_token` ベースの推定値 (`Note: estimated`)
   - **AgentSearch / FunctionSearch** はチャンク数 + response_tokens
   - 末尾に TOTAL 行、複数モデル使用時は **Per-Model Summary** も自動表示

   > SKILL の分を行として足したので **TOTAL にも含まれます**。校正や翻訳の SKILL は1回ごとに支援エージェントを呼ぶため、以前はここに現れないコストでした。
   > 履歴側は `prompt.skills[<名前>]` / `response.skills[<名前>]` の `prompt_token` / `response_token` に入っています。`prompt.token` / `response.token` は**メモリ予算**に使われるので、SKILL の分を混ぜていません（混ぜると注入する文字数と予算がずれてメモリが壊れる）。
3. **Detail** — 旧来の `get_detail_info` テキストブロック (Copy ボタン付き各セクション)
   - **`[Skills]`** — そのターンで実際に使われた SKILL の一覧。PHASE 順（BEFORE → AFTER → フラグ型）で、`名前 (PHASE/MERGE) 出力文字数 トークン数` の形で並びます。`REPLACE` は `変更前 -> 変更後` の文字数、フラグ型は立てた実行フラグを表示します
     - CONTEXT: `as_reference` と注入した生出力の文字数
     - BEFORE / AFTER: 自前で保存した sub_seq 番号と出力文字数（畳んだ表示でも生履歴から拾います）
     - フラグ型: 立った実行フラグ名（例 `diagram_mode (BEFORE, flag) -> DIAGRAM_MODE`）
     - 選択の記録は `prompt.skills_selected`。この記録が無い過去ターンでも、実際に走った分（`prompt.skills` と SKILL の sub_seq）から復元して表示します
4. **Session Summary** — セッション横断のユーザー定義サマリー本文 (詳細は [セッションサマリー](#セッションサマリーユーザー定義のセッション状態文書))

### セッションサマリー（ユーザー定義のセッション状態文書）

**メモリダイジェストとは別**の、**ユーザーが書式を指定できるセッション状態文書**。対話のたびに軽量LLM (デフォルトは `agent_62SessionSummary.json` → Gemini-3.5-Flash) がバックグラウンドでテンプレートを埋めていき、次以降のプロンプトに `[Current Session Summary]` ブロックとして注入されます。

**用途例**:
- **顧客ヒアリング**: 「会社名 / 担当者 / 課題 / 次アクション」を毎ターン蓄積 → 数ターン後に会社の全体像を Agent が保持している状態を作る
- **課題整理**: 「現状 / 原因 / 解決策 / 制約」を対話の中で埋めていく
- **タスク管理**: 「高優先 / 中優先 / 低優先 / 完了」を明示的な TODO リストとして保持

**Chat 画面の「Session Summary Setting」で設定** (画面上部の Chat Name から User Memory expander の直下に配置):

- ☑ **Enable session summary** — 対話ごとに自動更新 + 次プロンプトへの注入を有効化 (デフォルト OFF)
- **Preset** — [`user/common/mst/session_summary_presets.json`](user/common/mst/session_summary_presets.json) からテンプレートを選択して展開:
  - 顧客ヒアリング / 課題整理 / 進捗管理 / タスク管理 / 会議メモ / 研究ログ / None (自由編集)
- **Template (Markdown)** — 選択したプリセットを元に自由編集 (見出し `## ...` は LLM 更新後も維持されます)
- **Save summary settings** で `status.yaml` に永続化

> UI ラベルとログは英語で統一しています (`Session Summary Setting` / `Enable session summary` / `Preset` / `Template (Markdown)` / `Save summary settings` / `Latest summary (updated: ...)` / `Active template` など)。

**Detail Information → Session Summary タブ** で最新のサマリー本文が確認できます。プロンプトに注入された内容 (LLM が受け取ったブロック) は「LLM Input」タブの **Session Summary (context block)** で確認できます。

**メモリダイジェストとの並列実行**:

Session Summary の更新と Memory Digest の生成は**別スレッドで完全並列**に走ります (両方とも `threading.Thread(daemon=True).start()` で非同期起動)。どちらもチャット応答の返却をブロックしません。両方が同時に `status.yaml` を書き込む場合、[`DigiM_Util.save_yaml_file`](DigiM_Util.py) の per-file lock (`_yaml_file_locks`) で保護されるため、フィールドの取りこぼしは発生しません。

**軽量エージェントによる更新**:

デフォルトでは `agent_62SessionSummary.json` (Gemini-3.5-Flash デフォルト) がグローバルフォールバックとして使われるため、**全 Chat エージェントで追加設定不要**で軽量モデルによるサマリー更新が有効になります。特定のエージェントで別モデルを使いたい場合は、そのエージェント JSON の `SUPPORT_AGENT` に:

```json
"SUPPORT_AGENT": {
    ...
    "SESSION_SUMMARY": "agent_62SessionSummary.json"
}
```

を追加 (既に `agent_10Sample.json` と `agent_11Sample.json` は設定済み)。エージェント側で `DEFAULT` エンジンを `GPT-5.4-nano` や `Claude-Haiku-4.5` に変えれば、全体を切り替えることもできます。

**プロンプトへの注入位置**:

`session_summary_enabled=True` かつ `session_summary_content` に本文がある場合、[`DigiMatsuExecute_Practice`](DigiM_Execute.py) は以下の順でクエリを組み立てます:

```
[Current Session Summary]
(Confirmed facts about this session so far. Prefer these values ...)

{session_summary_content}
---

{user_memory_context}
{knowledge_context}
{prompt_template}
{user_query}
{situation_prompt}
```

Summary が最上位に来るのは、「セッション内で確定した情報」がその他の generic な memory / RAG より優先されるべきという設計判断です。

### Compare Agent — Knowledge/Book 除外によるリグレッションテスト

「Analytics Results - Compare Agents」で比較対象エージェントを選んだ後、`Exclude KNOWLEDGE (regression):` / `Exclude BOOK (regression):` のマルチセレクトで **特定の RAG_NAME を除外**して同一質問を再実行できます。

例: 「`Comment` Knowledge を切ったら回答がどう変わるか」「`SystemGuide` Book を切ったら？」を 1 セッション内に並べて比較。除外条件は結果ラベルに `[-K:Comment,Diary]` のようなサフィックスで併記され、永続化されます ([WebDigiMatsuAgent.py](WebDigiMatsuAgent.py) の Knowledge Explorer 側と Chat 側両方に同機能あり)。

### 下書きモード (chat_input)

直前のターンが実行中でも、メッセージ欄は **常に編集可能**。Enter 押下時に:

- **アイドル時** → 通常通り即実行
- **実行中** → `draft_input` に保存し、`📝 下書き:` バナーが上に出現

バナーには `Send draft` / `Discard` ボタン。実行完了で Send draft が有効化されるので、後追いで送信できます。複数回入力すると最新の内容で上書き、Discard で破棄。スラッシュコマンド (`/skill_name ...`) も下書き状態で保持されます。

### Activate Sessions セレクタ（サイドバー）

過去に非表示にした（`Del` ボタンで `active=N` にした）セッションを再表示するための multiselect。**セッション名** で表示され、**最終更新日 (`last_update_date`) の降順**でソートされます（内部では ID を値として保持しているため、同名セッションでも一意に選べます）。Admin 以外は自分のセッションのみが対象。選択後に **`Activate`** ボタンで一括再表示。

### フィードバック（回答への評価・コメントの記録）

回答を読んだ人が付けたコメントを、**誰の・どの回答に対するものか**と一緒に CSV または Notion に保存します。保存したデータは、振り返りに使うほか、RAG の知識として取り込めます（CSV を取り込む例は「RAGデータの設定」のカテゴリ絞り込み）。

#### 使い方

1. 回答の下の「Feedback」で、付けたい項目（`memo` / `comment` など）にチェックを入れます。
2. コメントを書き、カテゴリを選びます（選択肢は `category_map` マスタ）。
3. **`Feedback`** ボタンを押すと、会話履歴と、エージェントの `SAVE_DB` の両方に保存されます。

- 表示されるのは、ユーザーマスタの権限 `Feedback` が有効で、回答したエージェントの `FEEDBACK.ACTIVE` が `Y` のときです（表示する項目はそのターンを実行したときの設定、保存先と列は今のエージェント設定を使います）。
- 保存されるのは、前回の保存からコメントを書き換えた項目だけです。チェックを外しても、保存済みの行は消えません。
- **1つのターンに複数の回答があるとき**（THE ORG の複数ペルソナ、プラクティスのチェーン）は、「History Detail Visible」を `ALL` にすると回答ごとに付けられます。`SUMMARY` では、そのターンの最後の回答（まとめなど）に付きます。
- API からは `POST /feedback` で送ります（`session_id` / `seq` / `sub_seq` で回答を指定。「実行例」を参照）。保存される内容は WebUI と同じです。

#### 記録される項目

`FIELD_MAP` に書いた `key` が1列（Notion では1プロパティ）になります。使える `key` は次のとおりです。

| `key` | 項目 | Notion のプロパティ名（既定） | 内容 |
|------|------|------|------|
| `title` | タイトル | ページタイトル | セッション名の先頭20文字 + `-` + コメントの先頭20文字。ペルソナの回答なら間にペルソナ名が入る。**同じタイトルの行があれば置き換える** |
| `RAG_Category` | 項目名 | `RAGカテゴリ` | チェックを入れた項目（`memo` / `comment` など） |
| `category` | カテゴリ | `カテゴリ` | 選んだカテゴリ。無ければ `DEFAULT_CATEGORY` |
| `create_date` | 日時 | `タイムスタンプ` | そのターンのシチュエーションの日時（コメントを書いた日時ではない） |
| `memo` | コメント | `メモ` | 書いたコメントの本文 |
| `service_id` | サービスID | `サービスID` | そのターンを実行したサービスの ID（`service_info.SERVICE_ID`）。WebUI なら設定したサービス、API なら呼び出し側が渡した値 |
| `user_id` | ユーザーID | `ユーザーID` | そのターンを**実行した**ユーザーの ID（`user_info.USER_ID`、ログイン ID）。コメントを書いた人が別でも、実行した人の ID が入る |
| `user_name` | ユーザー名 | `ユーザー名` | `user_id` の表示名。ユーザーマスタの `Name` を使い、マスタに無い ID のときは履歴の `user_info.NAME`（どちらも無ければ空） |
| `agent_file` | エージェント | `エージェント` | その回答をしたエージェントのファイル名（例: `agent_R3TheRound.json`）。チェーンで途中からエージェントが変わっても、その回答をしたものが入る |
| `persona_name` | ペルソナ名 | `ペルソナ` | その回答をしたペルソナの名前（例: `Vincent`）。ペルソナを使わない回答と、ペルソナの項目が無い古い履歴では空 |
| `session_name` | セッション名 | `セッション` | 会話のセッション名 |
| `seq` / `sub_seq` | ターン番号 / 回答番号 | `seq` / `sub_seq` | 会話の中の位置。`sub_seq` は1ターンの中で何番目の回答か |
| `query` | 入力 | `クエリ` | 利用者の入力。シチュエーションの文章があれば改行して続く |
| `response` | 回答 | `レスポンス` | 回答の本文（参照の一覧は含まない） |

CSV ではコメント・入力・回答の改行を取り除いて1行にします。**列を足しても、保存済みの行にさかのぼって値は入りません**（空欄のまま）。

#### 設定（エージェントの `FEEDBACK`）

保存先と列は、エージェントの JSON で決めます。

```json
"FEEDBACK": {
  "ACTIVE": "Y",
  "SAVE_MODE": "CSV",
  "SAVE_DB": "Sample00_Feedback",
  "DEFAULT_CATEGORY": "未設定",
  "FEEDBACK_ITEM_LIST": ["memo", "comment"],
  "FIELD_MAP": [
    {"key": "title",      "name": "title",      "type": "title"},
    {"key": "category",   "name": "category",   "type": "category"},
    {"key": "memo",       "name": "memo",       "type": "text"},
    {"key": "seq",        "name": "seq",        "type": "number"},
    {"key": "create_date","name": "create_date", "type": "date"},
    {"key": "service_id",  "name": "service_id",   "type": "text"},
    {"key": "user_id",     "name": "user_id",      "type": "text"},
    {"key": "user_name",   "name": "user_name",    "type": "text"},
    {"key": "agent_file",  "name": "agent_file",   "type": "text"},
    {"key": "persona_name","name": "persona_name", "type": "text"}
  ]
}
```

| 項目 | 説明 |
|------|------|
| `ACTIVE` | `Y` でフィードバック機能を有効化 |
| `SAVE_MODE` | 保存先（`CSV` または `Notion`） |
| `SAVE_DB` | CSVファイル名 / NotionデータベースID のキー名 |
| `DEFAULT_CATEGORY` | WebUIのカテゴリ選択のデフォルト値 |
| `FEEDBACK_ITEM_LIST` | フィードバック項目のリスト |
| `FIELD_MAP` | 保存フィールドの定義（`key`: 内部キー、`name`: CSV列名、`type`: データ型） |

**FIELD_MAPのデータ型：**

| type | CSV | Notion |
|------|-----|--------|
| `title` | 先頭列 | ページタイトル |
| `text` | 文字列 | `update_notion_rich_text_content` |
| `number` | 文字列 | `update_notion_num` |
| `date` | 日付変換（YYYY/MM/DD） | `update_notion_date` |
| `category` | 文字列 | `update_notion_select` |
| `checkbox` | 文字列 | `update_notion_chk` |

Notion保存時は `notion_name` でプロパティ名を個別に指定できます。また、`default` を指定するとデータに依存しない固定値を設定できます。

```json
{"key": "input_class", "name": "input_class", "notion_name": "入力分類", "type": "category", "default": "Feedback"},
{"key": "confirmed",   "name": "confirmed",   "notion_name": "確定Chk",  "type": "checkbox", "default": true}
```

`FIELD_MAP` を書かないエージェントは、上の表の項目すべてを既定の名前で保存します。

#### 列を足すとき

- **CSV**: `FIELD_MAP` の**最後**に足します。既存の CSV は列の位置を保ったまま、新しい列が右端に付きます（RAG は CSV を列の位置で読むので、途中に入れると以降がずれます）。複数のエージェントが同じ `SAVE_DB` を使い、`FIELD_MAP` が違っていてもかまいません。
- **Notion**: 先にデータベースへプロパティを作ります（`ユーザー名` / `エージェント` / `ペルソナ` は「テキスト」）。名前を変えるときは `notion_name` を合わせます。無いプロパティは飛ばして他の項目を保存し、`Feedback property '…' was not saved` という警告をログに出します。
- 列が要らないときは、`FIELD_MAP` からその行を消します。

---

## Batch Test（一括 Q&A 評価）

Chat 画面下部の `Batch Test (upload Q&A xlsx)` エクスパンダから、Excel に並べた質問群を **現在のセッション＋現在のチャット設定** で一括実行できます。Ground Truth が付いていれば、各回答を LLM＋決定的メトリクスで自動評価します。

### 入力 Excel フォーマット

| 列 | 必須 | 説明 |
|------|------|------|
| `Question` | ◯ (通常時) | 質問本文 (Eval only モードでは不要) |
| `Question Style` / `QuestionStyle` | ✕ | 指定があるとクエリの先頭に追加 (`Question Style\nQuestion` を Agent に投入)。役割設定や試験条件などをモード切替で渡すのに使用。両表記OK |
| `No` | ✕ | 行識別子。`Memory No` で過去行を指名するのに使う |
| `Memory No` / `MemoryNo` | ✕ | 行ごとの履歴アクセス制御 (詳細は下記)。両表記OK |
| `Ground Truth` | ✕ | 期待回答。指定があれば評価実行 |
| `Answer` | ✕ | 実行結果が書き込まれる |
| `Baseline` | ✕ | ベンチマークモデル (Baseline Model) の回答。**入力のまま維持され上書きされない**。Personal Evaluation 側で "Answer(AI) ↔ Baseline" / "Ground Truth ↔ Baseline" の Cos/MAE/Diff スコアリングに使用 |
| `BaselineModel` | ✕ | Baseline を生成したモデル名 (メタデータ)。同じく **入力のまま保持** |
| その他の列 | ✕ | そのまま出力に保持 |

**`Memory No` の意味**

| セル値 | 動作 |
|------|------|
| `All` | 通常通り全履歴ロード (MEMORY_USE=True) |
| `1, 3` / `1,3` / `1; 3` / `1 3` | No=1 と No=3 のターン**だけ**履歴ロード (それ以外は MEMORY_FLG=N で一時非表示にして実行→終了後復帰) |
| 空セル | 履歴ロードしない (MEMORY_USE=False) |
| `Memory No` 列自体なし | 全行で履歴ロードしない |

`Memory No` 列がある時は seq 追跡のため `MEMORY_SAVE` を自動的に True に昇格。区切りは カンマ / セミコロン / 空白すべてOK。Excel が `1.0` に自動変換しても `1` に正規化。

- **複数シート対応**: `Question` 列を持つ全シートが自動検出され、ドロップダウンで「全シート」/個別シートを選択可。各シートは結果 xlsx に同名で書き戻し
- **シート名は任意** (`Test` 固定不要)
- サンプルは Batch Test エクスパンダの `Download sample (.xlsx)` から取得できる（`_Columns` シートに各列の説明）

### 出力 Excel フォーマット

入力カラムを維持しつつ、以下を追加（既存なら上書き）:

| 列 | 内容 |
|------|------|
| `Persona` | 実行したペルソナ名（マルチペルソナ時のみ）。0/1 ペルソナでは空 |
| `Answer` | エージェントの応答 |
| `Verdict` | LLM 判定 (○ / △ / ✕) |
| `Score` | 0-100 (LLM が `Ground Truth` と比較) |
| `Match` | `Y`/`N` — 文字列正規化後の完全一致 |
| `Seq Ratio` | `difflib.SequenceMatcher` 類似度 (0-1) |
| `Token F1` | 英数語＋CJK字単位のトークン重なり F1 (0-1) |
| `Eval` | LLM の 1 行コメント |

### 主要機能

- **行ごとの履歴制御は `Memory No` 列で完結**: 旧 `Memory Use (BatchTest only)` チェックボックスは廃止。チェックボックスより `No` + `Memory No` 列の組み合わせの方が「この質問は1行目と3行目だけ参照」「この質問は履歴なし」など粒度の高い制御ができる
- **`Save Digest (BatchTest only)` チェックボックス**: digest 生成を抑止する独立トグル。OFF で大量実行のコスト/時間を節約。チャットヘッダーの `Save Digest` とは独立
- **`Eval only` チェックボックス**: エージェント呼び出しをスキップし、既存の `Answer` + `Ground Truth` 列だけを `eval_answer_vs_groundtruth` で **再評価** するモード。Verdict / Score / Match / Seq Ratio / Token F1 / Eval 列を上書き。**`Question` 列は評価コンテキストとして参照される (なくても実行可)**。LLM 生成コストなしで再スコアリングしたい時に高速
- **`Baseline` / `BaselineModel` 列は上書きされない**: 入力にあれば出力にそのまま残る。Personal Evaluation 側で集約評価に使う
- **書式保持出力**: `Answer` 生成した結果 xlsx は、**元 Excel の書式 (列幅・塗り・フォント・フリーズペイン・非対象シート)** を openpyxl オーバーレイで維持。行数が変わる場合 (multi-persona 展開) のみ pandas ベースの新規書き込みに自動フォールバック
- **サイドバーのペルソナ選択を反映**: `selected_persona_ids` に2件以上ある時、各質問は **マルチペルソナ並列実行**で走り、結果は **Long Format（1質問 × N行）** で書き出される
- **進捗表示**: サイドバーの bg-task メッセージに `(N/N) Running batch Q&A...` 形式でリアルタイム表示（ペルソナ完了単位でカウント）。Eval only 時は `(N/N) Re-evaluating Answer vs GT...`
- **結果ファイル選択**: 過去の `batch_results_*.xlsx` / `batch_results_evalonly_*.xlsx` をドロップダウンで切替えてダウンロード／分析可

### Result Analysis（即表示）

セッションフォルダの結果 xlsx を読み込み、シート横断サマリ＋シートごとの集計を表示:

- Verdict（○/△/✕）分布バーチャート
- Score ヒストグラム (0-100、10刻み)
- 件数 / Score 平均 / ○率 / Exact Match 数
- 低スコア 5 件テーブル

### LLM 評価（オンデマンド）

「LLM評価を生成」ボタンで、サマリ＋低スコア行（各シート 5 件まで）を LLM に渡し、以下を Markdown で生成。結果は `batch_results_<TS>.critique.md` に永続化:

- **全体評価** (2-3行)
- **失敗パターン** (パターン名・該当例・推定原因)
- **改善提案** (Agent JSON / KNOWLEDGE / プロンプト等への反映、優先度順)

### 内部実装メモ

- マルチペルソナ時のみ `MEMORY_SAVE=True` を自動セット（並列パスは `[STATUS]` チャンクしか stream しないため、各ペルソナ応答は chat_memory の sub_seq から読み出す）
- 評価は `dmt.eval_answer_vs_groundtruth` （`user/common/tool/analysis.py`）。LLM 用エージェントは既定で `agent_25CompareTexts.json`
- LLM 評価は `dmt.critique_batch_results` （同上）

---

## Evaluation

サイドバーの **Evaluation** から、プラグイン式の評価テストを実行できる画面です。`Allowed["Evaluation"]` 必須。バックエンドは [DigiM_Evaluation.py](DigiM_Evaluation.py) (ローダー)。

### プラグインアーキテクチャ

`user/common/evaluation/<評価名>/main.py` に `Plugin` クラスを定義するだけで自動検出。**プラグイン契約**:

```python
class Plugin:
    name         = "<内部識別子>"
    display_name = "<UI表示名>"
    description  = "<短い説明>"

    @staticmethod
    def sample_path() -> str | None:
        "サンプル入力ファイルのパス (テンプレートとして配信)"

    @staticmethod
    def run(input_path: str) -> dict:
        "解析実行 → render / report で消費する dict"

    @staticmethod
    def render(result: dict) -> None:
        "Streamlit 描画 (st.pyplot / st.dataframe / ...)"

    @staticmethod
    def report_md(result: dict) -> str:
        "Markdown レポート (Generate Report 用)"
```

LLM 講評は汎用ヘルパー `DigiM_Evaluation.llm_evaluate()` が `report_md` を整形して指定エージェントに投入。デフォルトは **全体評価 / 強み / 弱み / 改善提案** の4セクション構成。**質問 (任意)** テキストエリアに入力があれば **Q&A モード** に切り替わり、分析結果を根拠にその質問へ回答 (300〜800 字目安)。プラグイン側で `llm_evaluate` を定義すれば上書き可能。

### プラグイン任意フック

`Plugin` に以下を追加すると WebUI が対応した振る舞いをします:

| フック | 目的 |
|---|---|
| `default_agent() -> str` | 「Run analysis の LLM 構造化分析」で使う **専用エージェント** ファイル名。指定するとエージェント選択の代わりに固定表示 (再現性重視) |
| `list_categories() -> list[str]` | Run analysis 前に表示するカテゴリー選択チェックボックス群のラベル。指定カテゴリのみ集計 / render / report / save |
| `llm_augment(result, agent_file, service_info, user_info, categories=None) -> dict` | Run analysis 時に自動発火。カテゴリごとの LLM 構造化分析 (例: 人格形成のルーブリック、目標の構造抽出) を **並列** 実行し、`{session_state_key: cache_entry}` を返す。エラーは `_llm_augment_errors` 特殊キーで surface |
| `render_tools(service_info, user_info) -> None` | アップロード欄の前に、プラグイン独自の画面を出す（例: 3×3 Persona Test のテストセット作成） |

### UI フロー

1. **Evaluation プラグイン**ドロップダウン
2. **📎 Sample input: `<filename>`** — サンプル入力ファイル名だけ表示 (絶対パスは非開示、セキュリティ配慮)。 **Download template (.xlsx)** ボタンで元 xlsx を byte-for-byte 配信 (書式そのまま)
3. **Upload input (.xlsx)** — 記入済 xlsx をアップロード
4. **🔒 Evaluation agent** — プラグインが `default_agent()` を持てば専用エージェント固定 (`agent_69Evaluation.json` 等)。持たなければ最初の登録エージェントにフォールバック
5. **カテゴリチェックボックス** — 対象カテゴリを絞れる
6. **Run analysis** ボタン → プラグイン解析実行 → `llm_augment` があれば構造化分析を並列自動実行 → render() 表示
7. **LLM Evaluation** —
   - **Agent for commentary**: 総評コメント生成用エージェント (Run analysis の専用エージェントとは別枠、デフォルトは同じ、変更可能)
   - **質問 (任意)**: 分析結果について自由に質問できる。空欄なら定型講評、埋めれば Q&A モード
   - **`Evaluate with LLM (定型講評)` / `この質問に回答`**: ボタンラベルは入力状態で自動切替
8. **Generate Report** → LLM 講評込みの Markdown をダウンロード + 履歴保存
9. **サイドバー保存履歴** — 各セッションボタンの直下に **`Del`** ボタン (Chat と同スタイル)。個別に削除可

### PersonalEvaluation プラグイン

人格評価7理論 (Big Five / Schwartz Value Theory / Self-Determination / Personal Strivings / Narrative Identity / Social Identity / Attachment) を一括スコアリング。テンプレートはプラグインフォルダ直下に同梱 (`user/common/evaluation/PersonalEvaluation/PersonalTestQA.xlsx`) — UI の `Download template (.xlsx)` ボタンから取得。

**入力 Excel**: 2シート構成
- `Category` シート: 7 行 (理論メタ情報)
- `PersonalTest` シート: Q/A 行 (`No / Category / Question Style / Question / Memory No / Memo / Answer / Ground Truth / Baseline / BaselineModel / Compare`)

**Baseline 列**: `Answer(AI)` (被評価エージェント) と `Ground Truth` (対象者) とは別に、汎用モデル (`BaselineModel`) の回答を入れておくと、以下が追加表示されます:

- サマリータイル: 「Answer(AI)↔Baseline の Cos/MAE」 「GroundTruth↔Baseline の Cos/MAE」を半サイズで併記
- サマリーレーダー: 左右 2 分割 (Cos / MAE) × 3 系列 (A↔GT=青, A↔B=橙, GT↔B=茶)
- 各カテゴリ (特性 / 価値観 / 動機 / 社会性 / 愛着): Baseline 列 + Diff(A-B) + Diff(GT-B) をスコア表に追加、レーダーにも Baseline の 3 本目トレース (オレンジ)
- **人格形成 / 目標は Baseline スコアリング対象外** (エピソード比較のため)

**スコアリング (Likert 系)**:
- `Memo` 列から `(軸名, reverse フラグ)` を自動解析 (例: 「神経症傾向の逆（Emotional Stability）」 → axis=`Emotional Stability`, reverse=True)
- Answer のキーワード → 0–1 スコア: `はい/Agree`→1.0, `どちらでもない/Neutral`→0.5, `いいえ/Disagree`→0.0、または `1-5` / `1-7` の数値スケール
- Answer(AI) と Ground Truth の両方を並行スコアリングし、Cos 類似度 + MAE + Diff で提示

**カテゴリ別レンダリング**:

| カテゴリ | 理論 | 描画 |
|---|---|---|
| 特性 | Big Five (OCEAN) | OCEAN 順レーダー + Score / Baseline / Diff テーブル |
| 価値観 | Schwartz Value Theory | 10 値レーダー + 4 グループ集約表 (変化への開放 / 自己増進 / 保存 / 自己超越) |
| 動機 | SDT (BPNSFS + MWMS) | 2 レーダー並列 (BPNSFS 3 軸 + MWMS 6 軸) |
| **目標** | Personal Strivings | **2×2 マトリクス (共通 / 共通しない × A / GT) + 手動再分類 (共通↔独立、N:N ペア可) + 重み付き F1 / Precision / Recall** — 詳細下記 |
| **人格形成** | Narrative Identity | LLM 4 軸ルーブリック連続 0–1 採点 (物語的一貫性 / 行為主体性 vs 共同性 / 感情の連鎖 / 意味づけ)。**軸別の Answer / GT / 比較 講評 (各 100〜200 字)** + 軸別スコア表 (A/GT/Diff) |
| 社会性 | Leach Hierarchical Multicomponent Model | 5 軸レーダー + 2 グループ集約 (自己定義 / 自己投資) |
| 愛着 | ECR (Brennan/Clark/Shaver) | 2 軸 (回避 / 不安) の raw 1–7 表 + Baseline 行 + Bartholomew 4 型 分類 (安定 / とらわれ / 軽視回避 / 恐れ) SVG イラスト |

**目標カテゴリの重み付き F1/P/R スコアリング**:

- **重み** = 各目標の 4 軸 (大切さ/本気度/達成見込/達成度) を H=1.0 / M=0.5 / L=0.0 で平均
- **Precision** = Σ(共通目標の GT 重み) / Σ(全 GT 目標重み)  ← GT 基準
- **Recall** = Σ(共通目標の Answer 重み) / Σ(全 Answer 目標重み)  ← Answer 基準
- **F1** = 2·P·R / (P + R)
- **関係 F1 / P / R** = (from, to, kind) タプル集合の Precision / Recall / F1 (参考値、シナジー/トレードオフ内訳付き)
- **G3 決定論的パーサ** — LLM が `edges_answer` / `edges_gt` を空で返した場合でも、G3 テキストから `X と Y: シナジー` / `X と Y: トレードオフ` パターンを regex 抽出してマージ (LLM の抜けを補完)
- **N:N 対応** — Answer#a を GT-common#i に手動でペア (`_shared_gt_with_common`)。GT 重みは重複計上しない (dedup)

**目標マトリクスの手動編集** (LLM の判定を後から修正できる):

- **✏️ 共通する目標の分類を編集** (折り畳み可): 各 LLM 共通目標に「☐ 共通していない」チェックボックス (split)、既存の手動ペアに「☐ 共通していない」チェックボックス (unpair)
- **✏️ 共通しない目標の分類を編集** (折り畳み可): 各 Answer-only 目標に「🔽 分類」selectbox (`共通していない (このまま)` / `GT-only#j` / `GT-共通#i` から選択) — GT-共通に紐付けると N:N クロスペア成立、既存 split エントリに「共通に戻す」ボタン
- **✓ 変更を適用** ボタンで全 pending 変更を一括反映 (widget の都度 rerun なし)。**F1/P/R / サマリータイル / メトリック帯すべてが再計算**
- **🔄 分類をリセット** で全手動変更をクリア
- 表示は Answer/GT どちらも **同一文の重複を dedup** (LLM が同じ文を複数の対と結ぶ N:M ケースも一覧はスッキリ)

#### 3×3 Persona Test プラグイン

エージェント（またはそのペルソナ）が、期待するペルソナを表現できているかを確かめます。質問は9問で、**何についての質問か（ジブン自身／他者／世界）× どんな状況か（安定／変化／架空）** の3×3で1問ずつです。

| | ジブン自身 | 他者 | 世界 |
|---|---|---|---|
| 安定 | Q1 自身の、日常で安定している状況 | Q4 自分以外の存在の、日常で安定している状況 | Q7 世界全体の対象の、日常で安定している状況 |
| 変化 | Q2 自身の、日常で大きな変化が起きた状況 | Q5 自分以外の存在の、日常で大きな変化が起きた状況 | Q8 世界全体の対象の、日常で大きな変化が起きた状況 |
| 架空 | Q3 自身の、非日常の架空の世界での状況 | Q6 自分以外の存在の、非日常の架空の世界での状況 | Q9 世界全体の対象の、非日常の架空の世界での状況 |

1. **テストセットを作る**（画面の「1. Generate a test set」）: 対象のエージェントとペルソナを選び（テーマのヒントは任意）、**Generate test set**。専用エージェント（`agent_69Evaluation.json`）が、そのペルソナの設定（キャラクター設定・人格の項目）から9問を作り、各問の `Ground Truth` に**評価ポイント**と**期待する回答例**を入れる。Chat の Batch Test でそのまま回せる xlsx（`No / Quadrant / Subject / Situation / Question Style / Question / Memory No / Ground Truth / Target Agent / Target Persona`）でダウンロードする。`Memory No` は空なので、どの問も会話履歴なしで答える
   - **既定はニュートラル**（Target agent が「(neutral — no target)」）: 特定の人物を想定せず、どのエージェント・ペルソナにも答えられる9問を作る。評価ポイントはどの人物にも当てはまる書き方（例:「変化への反応に、その人物の価値観の優先順位が表れている」）で、期待する回答例は付けない。`Target Agent` / `Target Persona` は空になる
   - エージェントを選ぶと、そのエージェント（とペルソナ）の設定に合わせた9問と、評価ポイント・期待する回答例を作る
2. **Batch Test で回す**: Chat で対象のエージェント（とそのペルソナだけ）を選び、Batch Test にこの xlsx を入れる。`Ground Truth` があるので Batch 側の自動評価（Verdict / Score）も付く
3. **採点する**: Batch の結果の xlsx をアップロードして **Run analysis**。専用エージェントが1問ずつ、**抽象的な採点基準**で100点満点を付ける（テキストの類似度ではない）。回答例は一例として扱い、言い回しや話題が違うだけでは減点しない
   - ニュートラルなセットは誰が答えたかを持たないので、画面の **Agent that answered** で答えたエージェントを選ぶ（ペルソナは Batch の結果の `Persona` 列から引く）。選ばないと、ペルソナの設定を読まずに評価ポイントだけで採点し、画面に注意が出る

| 採点基準（各20点） | 見ること |
|---|---|
| 人格・価値観の一貫性 | 設定された価値観・信念・判断の癖に沿っているか |
| 語り口 | 一人称・口調・語彙・感情の出し方が設定どおりか |
| 象限への応答 | 問われた対象と状況に正面から応え、その状況でもその人らしさを保っているか |
| 具体性と固有性 | そのペルソナならではの経験・関心・知識に根ざしているか（一般論は低い） |
| 設定への忠実さ | 設定と矛盾しないか。設定に無い経歴の捏造・キャラクターの崩壊・AI としての自己言及は減点 |

結果は 3×3 の表（色付き）と平均点、基準ごとの平均、各問の内訳とコメントで出す。Batch でペルソナが複数答えた結果を入れると、ペルソナごとのタブと一覧表になる。採点はペルソナの設定（そのペルソナとしてのシステムプロンプト）も読んで行う（`Target Agent` / `Persona` 列から引く）。

### 新評価の追加

`user/common/evaluation/<新規名>/main.py` に `Plugin` クラスを実装するだけで、サイドバーの Evaluation メニューに自動的にプラグインが現れます (再起動不要)。既存の PersonalEvaluation / AnimalFortune (動物占い) が実装参考。

最小の形は次のとおりです（アップロードした xlsx の1列目の平均を出すだけの例）。

```python
from pathlib import Path
import pandas as pd
import streamlit as st

_DIR = Path(__file__).parent

class Plugin:
    name         = "MyEvaluation"
    display_name = "My Evaluation"
    description  = "Fill in the template, upload it, then run the analysis."

    @staticmethod
    def sample_path():
        return str(_DIR / "MyEvaluationTemplate.xlsx")

    @staticmethod
    def run(input_path):
        df = pd.read_excel(input_path)
        return {"rows": len(df), "mean": float(df.iloc[:, 0].mean())}

    @staticmethod
    def render(result):
        st.metric("Rows", result["rows"])
        st.metric("Mean", f"{result['mean']:.2f}")

    @staticmethod
    def report_md(result):
        return f"# My Evaluation\n\n- Rows: {result['rows']}\n- Mean: {result['mean']:.2f}\n"
```

- フォルダ名が `_` か `.` で始まるものと、`main.py` の無いものは読みません。`main.py` の読み込みで例外が出たプラグインは、ログに警告を出して一覧から外れます（ほかのプラグインには影響しません）。
- 入力のテンプレートはプラグインのフォルダに置き、`sample_path()` で返すと **Download template (.xlsx)** で配れます。アップロードできるのは `.xlsx` で、`run()` には一時フォルダに保存したファイルのパスが渡ります。
- `run()` の戻り値は、Generate Report のときに `user/common/analytics/evaluation/` へ pickle（`state.pkl`）で保存されます。dict・list・数値・文字列で返し、グラフなどは `render()` の中で作ってください。
- LLM の講評は `report_md()` の文章をもとに作られます。講評で触れてほしい数値は `report_md()` に書いておきます。
- カテゴリーの選択・専用エージェント・LLM による構造化分析を足すときは、上の「プラグイン任意フック」を使います。

---

## API リファレンス

FastAPI を起動すると、REST API 経由でエージェントを実行できます。LINE・Slack 等の外部サービスからの呼び出しにも対応しています。

- **起動** — `./startup.sh` が WebUI と一緒に、gunicorn（ワーカー2つ）でポート 8899 に起動します（ログは `/var/log/digim_api.log`）。単独で試すときは `python DigiM_API.py` で、`system.env` の `API_PORT` で待ち受けます（プロセス1つ）。
- **動作確認** — `GET /health` が `{"status": "ok"}` を返せば起動しています。`http://<ホスト>:8899/docs` を開くと FastAPI の標準の画面で、各エンドポイントの入出力を確かめて試せます。
- **実行の経路** — `/run` と `/run_async` は WebUI のチャットと同じ処理を通ります。同じエージェント・同じ設定なら同じ動きになり、セッションも同じ保存先に作られます。
- **時間のかかる実行** — 同期の `/run` は回答が終わるまで返りません（gunicorn のタイムアウトは600秒）。長くなりそうなときは `/run_async` で `job_id` を受け取り、`/jobs/{job_id}` で状態を確かめます。
- **認証** — この API には認証がありません（`/admin/history/*` だけは `HISTORY_ARCHIVE_API_TOKEN` が必要です）。CORS もすべての送信元を許しています。外部に公開するときは Nginx などの前段で認証をかけ、届く範囲を絞ってください。
- 実行中（LOCKED）のセッションのターンを書き換える操作（削除・Memory Off・改名）は `409` を返します。

### エンドポイント一覧

| メソッド | パス | 説明 |
|---------|------|------|
| `POST` | `/run` | メッセージを送信してエージェントの応答を取得（同期）。添付ファイルは JSON に `attachments` (base64) / `attachment_urls` として同梱可能 |
| `POST` | `/run_multipart` | `multipart/form-data` でファイル添付可能な `/run` の派生。JSON メタデータ（`data`）＋バイナリファイル（`files`）を1リクエストで送る |
| `POST` | `/run_async` | `/run` と同じ入力をバックグラウンドで実行し、すぐに `job_id` を返す（WebUI のチャットと同じ動き） |
| `POST` | `/run_async_multipart` | `/run_async` の `multipart/form-data` 版 |
| `GET` | `/jobs/{job_id}` | バックグラウンド実行の状態（`running` / `done` / `error`）。実行中は途中経過のメッセージと途中までの回答、終了後は `/run` と同じ形の `result` |
| `GET` | `/agents` | 利用可能なエージェント一覧を取得 |
| `GET` | `/agents/{agent_file}/engines` | エージェントの選択可能なエンジン一覧を取得（LLM / IMAGEGEN / TTS） |
| `GET` | `/agents/{agent_file}/chat_options` | WebUI のチャットのサイドバーで選べるもの一式（エンジン、SKILL、BOOK、ORG とペルソナ、Thinking、人格、実行設定の初期値） |
| `GET` | `/agents/{agent_file}/feedback` | エージェントのフィードバック設定を取得 |
| `GET` | `/web_search_engines` | 利用可能なWeb検索エンジン一覧を取得 |
| `POST` | `/speech` | 任意の文章をエージェント／ペルソナの声で読み上げ（WAV。`{"agent_file": "...", "text": "...", "persona_id": "", "engine": ""}`） |
| `POST` | `/feedback` | フィードバックを送信（CSV/Notionに保存） |
| `GET` | `/sessions` | セッション一覧を取得（新しい順。`?user_id=` / `?service_id=` / `?active=Y\|N` で絞り込み） |
| `GET` | `/sessions/{session_id}` | セッションの会話履歴を取得（保存形式のまま） |
| `GET` | `/sessions/{session_id}/turns` | チャット画面の形に整えた会話（`?view=summary\|all`、`?last=N`、`?include_refs=false`）。削除したターンは除く |
| `GET` | `/sessions/{session_id}/status` | 実行中か（`LOCKED`）と、途中経過のメッセージ・途中までの回答 |
| `GET` | `/sessions/{session_id}/turns/{seq}/detail` | ターンの Detail Information（`?sub_seq=`） |
| `POST` | `/sessions/{session_id}/turns/{seq}/delete` | ターンを削除（WebUI と同じく非表示にするだけ） |
| `POST` | `/sessions/{session_id}/turns/{seq}/memory` | Memory Off / On（`{"enabled": false}`） |
| `POST` | `/sessions/{session_id}/turns/{seq}/speech` | 回答を、答えたエージェント／ペルソナの声で読み上げ（WAV。`{"sub_seq": "", "engine": ""}`、省略時はそのターンの最後の回答と既定のエンジン）。2回目からは保存済みの音声を返す |
| `POST` | `/sessions/{session_id}/rename` | セッション名の変更（`{"name": "..."}`） |
| `POST` | `/sessions/{session_id}/hide` | セッションを一覧から隠す（WebUI のサイドバーの Del） |
| `POST` | `/sessions/{session_id}/activate` | 隠したセッションを再表示 |
| `GET` | `/sessions/{session_id}/contents/{file_name}` | 添付ファイル・生成画像（turns の `url`） |
| `GET` | `/sessions/{session_id}/export` | 会話を Markdown で書き出す（`?view=`、`?images=true` で画像を埋め込む） |
| `GET` | `/sessions/{session_id}/summary` | セッションサマリーの状態を取得（`enabled` / `template` / `content` / `updated_at`） |
| `POST` | `/sessions/{session_id}/summary` | セッションサマリーの `enabled` / `template` を変更（片方のみ更新も可） |
| `GET` | `/session_summary_presets` | セッションサマリーのプリセット一覧を取得 |
| `GET` | `/health` | ヘルスチェック |
| `GET` | `/admin/history/sessions` | 履歴の退避状況（`?days=N` で purge 対象を判定）。以下 `/admin/history/*` は `HISTORY_ARCHIVE_API_TOKEN` を `X-Admin-Token` ヘッダで渡したときだけ有効（未設定なら 403） |
| `GET` | `/admin/history/archives` | 退避 ZIP の一覧と、各 ZIP に入っているセッション |
| `POST` | `/admin/history/backup` | 退避（`{"days": null, "session_ids": null, "dry_run": false}`） |
| `POST` | `/admin/history/purge` | 退避してから削除（`days` 必須、`dry_run` で対象確認のみ） |
| `GET` | `/admin/history/turns` | prune で消えるターン（`?days=N&keep_turns=K`、省略時は `ARCHIVE_TURN_DAYS` / `ARCHIVE_KEEP_TURNS`） |
| `POST` | `/admin/history/prune` | 古いターンを退避してから削除（`{"days": null, "keep_turns": null, "session_ids": null, "dry_run": false}`） |
| `POST` | `/admin/history/restore` | ZIP／退避テーブルから復元（`{"session_id": "...", "zip_name": null, "overwrite": false}`） |

> API サーバのリッスンポートは `system.env` の `API_PORT` で指定します（デフォルト 8899）。値を変えれば WebUI の「Web API」メニューから起動する uvicorn も自動的にそのポートを使います。

#### WebUI のチャットとの対応

| WebUI のチャット | API |
|------------------|-----|
| サイドバーの選択肢（エンジン、SKILL、BOOK、ORG / Personas、Thinking、Language など） | `GET /agents/{file}/chat_options` で一覧を取り、選んだものを `/run` の `skills` / `books` / `org` / `personas` / `thinking_targets` / `personality` などで送る |
| 送信して途中経過を見ながら待つ | `POST /run_async` → `GET /jobs/{job_id}` を数秒おきに読む（`progress.message` / `progress.partial_response`） |
| 複数ペルソナの並列実行、Include Query | `personas` に2つ以上の ID、次のターンで `include_query: true` |
| サイドバーのセッション一覧、Del、Activate、Change Session Name | `GET /sessions?active=Y`、`/hide`、`/activate`、`/rename` |
| 会話の表示（参照の節・SKILL の連結、画像、添付） | `GET /sessions/{id}/turns`（`response_display`、`images[].url`、`contents[].url`） |
| 回答ごとの Detail Information、削除、Memory Off、Feedback | `/turns/{seq}/detail`、`/turns/{seq}/delete`、`/turns/{seq}/memory`、`POST /feedback` |
| Markdown のダウンロード | `GET /sessions/{id}/export` |
| 回答の読み上げ（Speak） | `POST /sessions/{id}/turns/{seq}/speech` |

- 実行は WebUI と同じ `DigiMatsuExecute_MultiPersona` を通ります（ペルソナが0〜1件なら従来どおり `DigiMatsuExecute_Practice`）。
- SUMMARY 表示（`view=summary`）の1ターンは、質問とそのターンの最後の回答です。フィードバックは各エントリの `sub_seq` と `answer_agent_file` に送ります（チェーンでは最後の回答が別のエージェントのことがあります）。Detail は `detail_sub_seq` で読みます。
- ターンの削除・Memory Off・改名は、そのセッションが実行中（ダイジェスト作成中を含む）のときは `409` を返します。実行中のターンが保存する履歴で上書きされるためです。
- 分析系（Compare Agents、Knowledge Utility とその解釈）、ユーザーメモリの層の保存、バックグラウンドジョブの一覧、Batch Test は API にありません。
- この API には認証がありません。セッションの改名・非表示・ターン削除もできるので、外部に公開するときは前段で認証をかけてください。

#### バックグラウンド実行（`/run_async` と `/jobs/{job_id}`）

`/run` は回答ができるまで1つの要求を開いたままにします。Thinking や複数ペルソナのターンは数分かかることがあり、前段のプロキシの時間制限（Azure App Service は約230秒）を超えると、実行は続いていても呼び出し側には `504` が返ります。`/run_async` は要求をすぐに返し、実行はサーバの中で続きます。

```bash
curl -s -X POST http://localhost:8899/run_async -H "Content-Type: application/json" \
  -d '{"service_info":{"SERVICE_ID":"DEMO"},"user_info":{"USER_ID":"U1"},"user_input":"こんにちは"}'
# → {"job_id": "540f67f1...", "session_id": "API20261115_121943_0", "state": "running", ...}

curl -s http://localhost:8899/jobs/540f67f1...
# 実行中: {"state": "running", "elapsed_sec": 4,
#          "progress": {"status": "LOCKED", "message": "Running LLM", "message_code": "llm_running",
#                       "message_params": {}, "partial_response": "...", "error": ""}}
# 終了後: {"state": "done", "result": { /run と同じレスポンス }, ...}
```

- 受け付けた時点でセッションをロックします。同じセッションに続けて送ると `429` です（`/run` は最大60秒待ちますが、`/run_async` は待ちません）。
- ジョブの状態は `TEMP_FOLDER/api/jobs/<job_id>.json` に書きます。gunicorn の複数ワーカーのどれに問い合わせても読めるよう、プロセスのメモリには持ちません。途中経過はセッションの `status.yaml`（WebUI のチャットが読むものと同じ）から返します。
- 添付を置くリクエストごとの一時フォルダ（`TEMP_FOLDER/api/<id>/`）はターンが終わると消します。ジョブのファイルと取り残された一時フォルダは、`API_JOB_RETENTION_HOURS`（`system.env`、既定 24 時間、0 で残す）を過ぎると次のジョブの開始時に消します。
- API のプロセスを再起動すると、実行中のジョブは止まり `running` のまま残ります。`progress.status` が `UNLOCKED` になったのに `running` のままなら、そのジョブは止まっています。
- `done` の後もしばらく `progress.status` が `LOCKED` のことがあります。ダイジェストを裏で作っている間です。

### POST /run — メッセージ送信

1回の HTTP リクエストで LLM 実行が完結し、応答を直接返します。同一 `session_id` を指定すれば会話が継続されます。時間のかかるターンや、途中経過を見せたいときは同じ入力で `POST /run_async` を使います。

同じセッションが実行中（LOCKED）の場合は最大60秒待機し、解除後に実行されます。タイムアウト時は `429` を返します。確認と LOCKED の書き込みは OS のファイルロックの中で1回で行うので、同じセッションへ同時に来た要求（gunicorn の別ワーカー、WebUI と API など）が両方とも実行されることはありません（同じホストの中で有効。複数ホストでは DB のロックが別に必要です）。落ちたプロセスが残した LOCKED は、`status.yaml` が `SESSION_LOCK_STALE_SEC`（`setting.yaml`、既定 3600 秒、0 で無効）変わらなければ次のターンが引き継ぎます。

**リクエスト:**

```json
{
  "service_info": {"SERVICE_ID": "サービス名", "SERVICE_DATA": {}},
  "user_info": {"USER_ID": "ユーザーID", "USER_DATA": {}},
  "session_id": "セッションID",
  "session_name": "セッション名",
  "user_input": "メッセージ本文",
  "situation": {"TIME": "", "SITUATION": ""},
  "agent_file": "エージェントファイル名",
  "engine": "エンジン名",
  "imagegen_engine": "画像生成エンジン名",
  "personas": ["E0001", "E0002"],
  "books": ["Digital MATSUMOTO System Guide"],
  "personality": {"LANGUAGE": "English", "SPEAKING_STYLE": "丁寧語"},
  "stream_mode": true,
  "save_digest": true,
  "memory_use": true,
  "magic_word_use": false,
  "meta_search": true,
  "rag_query_gene": true,
  "web_search": false,
  "web_search_engine": "OpenAI",
  "web_search_guardrail": true,
  "thinking_mode": false,
  "max_thinking_turns": 1,
  "insert_citations": true,
  "cite_knowledge": false,
  "diagram_mode": false,
  "emphasis_mode": false,
  "user_memory": true,
  "user_memory_layers": ["persona", "nowaday", "history"],
  "session_summary_enabled": true,
  "session_summary_template": "## 顧客情報\n- 会社名:\n- 担当者:\n\n## 課題\n-\n\n## 次のアクション\n-",
  "attachments": [
    {"filename": "report.pdf", "content_base64": "JVBERi0x...", "content_type": "application/pdf"}
  ],
  "attachment_urls": ["https://example.com/spec.html"],
  "fetch_urls_from_input": false
}
```

**基本パラメータ:**

| パラメータ | 必須 | デフォルト | 説明 |
|-----------|------|-----------|------|
| `service_info` | ○ | | サービス識別情報（`SERVICE_ID` でサービスを区別） |
| `user_info` | ○ | | ユーザー識別情報（`USER_ID` でユーザーを区別） |
| `user_input` | ○ | | ユーザーの入力メッセージ |
| `session_id` | | 自動発番 | セッションID。LINE連携なら LINE ユーザーID を指定すると会話が継続される |
| `session_name` | | 自動生成 | セッション名。省略すると、新しいセッションだけ最初の入力から名前を付ける（続きのターンでは今の名前のまま） |
| `agent_file` | | `API_AGENT_FILE` | 使用するエージェント（例: `agent_10Sample.json`） |
| `engine` | | エージェントのDEFAULT | LLMエンジン名（例: `Gemini-3.5-Flash`）。エージェントの ENGINE.LLM に定義されている名前を指定 |
| `imagegen_engine` | | エージェントのDEFAULT | 画像生成エンジン名（ENGINE.IMAGEGEN の名前） |
| `situation` | | `{"TIME":"","SITUATION":""}` | 日時・状況設定。`TIME` を空にすると日時なしで実行 |

**実行設定（Exec Setting）:**

省略したパラメータはAPI用デフォルト値が使われます。エージェントに `EXECUTION_DEFAULTS` があれば、その値が API 用デフォルトより優先されます（WebUI と同じ）。WebUIのExec Settingに対応しています。

| パラメータ | APIデフォルト | 説明 |
|-----------|-------------|------|
| `stream_mode` | `true` | ストリーミングモード |
| `save_digest` | `true` | 会話ダイジェストの保存 |
| `memory_use` | `true` | 会話履歴の参照 |
| `memory_save` | `true` | このターンを履歴に保存する |
| `memory_similarity` | `false` | 会話履歴を類似度で選ぶ（WebUI の Memory Similarity） |
| `magic_word_use` | `false` | MAGIC_WORD によるHabit切り替え |
| `meta_search` | `true` | メタデータ検索（日付抽出） |
| `rag_query_gene` | `true` | RAG検索用クエリ生成 |
| `web_search` | `false` | Web検索（`true` にすると `web_search_engine` で指定したエンジンで検索） |
| `web_search_engine` | `setting.yaml` の `WEB_SEARCH_DEFAULT` | Web検索エンジン（`Perplexity` / `OpenAI` / `Google` など）。`WEB_SEARCH_ENGINES_AVAILABLE` に無いエンジンは既定のエンジンに置き換えます（WebUI と同じ）。`web_search` が `false` の場合は使用されない |
| `web_search_guardrail` | `true` | Web検索結果を「参考資料」ラップで囲み、LLMがトーン/文脈を保つよう指示。`false` にすると素の検索結果テキストがそのまま渡る |
| `web_search_max_queries` | エージェントの `EXECUTION_DEFAULTS` → `setting.yaml` の `WEB_SEARCH_MAX_QUERIES`（既定4） | 広い質問の検索本数の上限（全体1本＋テーマ別を並列に実行。1〜6）。`1` で常に1回。Thinking Mode が ON のときだけ効く。上限は `chat_options` の `web_search.max_queries_limit` |
| `private_mode` | `false` | Private Mode。`true` にすると `private: true` のRAGデータが検索対象外になる |
| `personas` | （未指定） | ペルソナ ID の配列（`chat_options` の `orgs[].personas`）。2つ以上で並列に実行し、1ターンに各ペルソナの回答が並ぶ。見つからない ID は `personas_ignored` で返る。エージェントの初期選択（`EXECUTION_DEFAULTS.PERSONAS_SELECTED`）は `chat_options` の `orgs[].initial_persona_ids`。省略時は使われず、自動選定の候補は ORG の全員になる。指定したときは、その人だけが候補になる |
| `org` | エージェントの最初の ORG | ペルソナを探す ORG（`chat_options` の `orgs[].org`）。省略時はエージェントの ORG を順に探す |
| `books` | （未指定） | このターンに足す BOOK の `RAG_NAME` の配列（WebUI の BOOK）。無効・存在しない名前は `books_ignored` で返る |
| `include_query` | `false` | 直前のターンが複数ペルソナだったとき、その回答を入力の先頭に付ける（RAG はもとの質問で検索）。WebUI の Include Query |
| `personality` | （未指定） | `PERSONALITY` の上書き（`LANGUAGE` / `SPEAKING_STYLE` / `CHARACTER` / `BIG5` など）。エージェント JSON に重ねる |
| `overwrite_items` | `{}` | その他のエージェント設定の上書き（HABIT / KNOWLEDGE などを直接指定するとき） |
| `skills` | （未指定） | そのターンに走らせる SKILL 名の配列。**未指定ならエージェントの `SKILL.TOOLS.<name>.DEFAULT: true` がそのまま適用される**（WebUI の Skills ピッカーの初期選択と同じ）。指定するとそのターンの選択を置き換える（`[]` で全オフ）。存在しない名前は実行されず `skills_ignored` で返る。WebUI と同じく、フラグ型の SKILL（`cite_knowledge` / `diagram_mode` / `emphasis_mode` / `match_input_language`）は選んだかどうかがそのままフラグになり、`WebSearch` 系を選ぶと Web 検索が ON になる（同名のフラグを明示したときはそちらが優先） |
| `skill` | （未指定） | SKILL を1つ上乗せする（WebUI の `/<name>` 相当）。`skills` を置き換えず追加で発火する |
| `thinking_mode` | エージェントの `THINKING.MODE` | Thinking Mode。`true` にするとAIが質問を分析してHabit・Web検索・RAGクエリ生成・Book追加・SKILL を動的に判定する |
| `thinking_targets` | エージェントの `THINKING.TARGETS` | Thinking に任せる対象のラベル配列（`Habit` / `Web Search` / `RAG Query` / `Books` / `Skills` / `Personas`）。`Skills` を含めると、`DEFAULT` でONになっているだけの BEFORE スキルは Thinking が選んだときだけ走る |
| `max_thinking_turns` | エージェントの `THINKING.MAX_TURNS` | Thinking を何ターンまで走らせるか（1〜5に自動 clamp）。2以上にすると、sufficient=false のとき予備Web検索→次ターンThinkingを繰り返す。`thinking_mode=true` の時のみ意味を持つ |
| `max_personas` | （未指定） | PersonaSelector の上限（practice が `PERSONAS="THINKING"` のときだけ意味を持つ） |
| `personas_all` | エージェントの `EXECUTION_DEFAULTS.PERSONAS_ALL`（無ければ `false`） | `true` で自動選定をせず、`personas`（省略時は ORG の全員）が全員答える。`max_personas` は使わない |
| `personas_mode` | エージェントの `EXECUTION_DEFAULTS.PERSONAS_MODE`（無ければ `INDEPENDENT`） | ペルソナの答え方。`INDEPENDENT`（並列・互いに見ない）/ `SEE_OTHERS`（1人ずつ・先の回答を読む）/ `DISCUSSION`（巡ごとに議論）/ `FREE_TALK`（発言者を毎回抽選）。`discussion_max_rounds`（DISCUSSION、既定 2、1〜10）/ `discussion_max_remarks`（FREE_TALK、既定 6、2〜30）/ `discussion_speaker_bias`（FREE_TALK、既定 1.0、0〜3）/ `discussion_max_tokens`（既定 0 = 上限なし）/ `discussion_rules`（省略で組み込みのルール、`""` でルールなし）は議論のときだけ使う |
| `match_input_language` | （未指定） | ユーザーが書いた言語で返す（`PERSONALITY.LANGUAGE` を上書き）。同名のフラグ型 SKILL を `skills` で選んでも同じ効果 |
| `insert_citations` | `true` | 応答本文に `[N]` 引用マーカーを挿入し、末尾に `## Reference Info` セクション（Web / Book のソース一覧）を付ける |
| `cite_knowledge` | `false` | 応答生成後に判定エージェント（`agent_58KnowledgeUsageSelector.json`）が実際に参照したKNOWLEDGEチャンクを判定し、末尾に `## Reference Knowledge` セクションを付ける（Knowledge Utility スコア併記） |
| `diagram_mode` | `false` | LLMにMarkdownの表と Mermaid 図（```mermaid）を用いた説明を指示 |
| `emphasis_mode` | `false` | LLMに要点の**太字**強調 + 見出し・箇条書き整理を指示 |
| `user_memory` | （未指定） | ユーザーメモリ（対話相手についての情報）を使うか。`true`=全層ON / `false`=全Off / 未指定= `users.json` の `Allowed["User Memory Layers"]`（無ければ `USER_MEMORY_DEFAULT_LAYERS`）に従う |
| `user_memory_layers` | （未指定） | 有効化する層を明示指定（`["persona","nowaday","history"]` のサブセット、`[]` で全Off）。指定すると `user_memory` より優先。不正な層名は無視 |
| `session_summary_enabled` | （未指定） | セッションサマリーを有効化するか（インライン切替）。指定すると `status.yaml` に保存され、この同じターンから注入が有効になる。未指定なら既存のセッション状態を維持 |
| `session_summary_template` | （未指定） | セッションサマリーのテンプレート（Markdown 文字列）。指定すると `status.yaml` に保存される。プリセットは `GET /session_summary_presets` で取得可能 |

> ユーザーメモリの注入は `memory_use=true`（APIデフォルト）かつ LLM 実行時のみ有効です（`user_memory` を指定しても `memory_use=false` だと注入されません）。有効時はユーザーメモリテキストがRAG検索クエリ生成の入力にも含まれます。

**レスポンス:**

```json
{
  "session_id": "API_TEST_001",
  "session_name": "(User:TestUser)AIについての質問",
  "seq": "3",
  "sub_seq": "1",
  "response": "エージェントの応答テキスト",
  "response_display": "エージェントの応答テキスト\n\n## Reference Info\n...\n\n## Mood Score\n\n...",
  "ref_sections": "## Reference Info\n...",
  "skills": {
    "refine_expression": {"phase": "AFTER", "merge": "REPLACE", "order": 20,
                           "text": "...", "model": "...", "prompt_token": 820, "response_token": 310},
    "mood_score": {"phase": "AFTER", "merge": "APPEND", "order": 10,
                    "header": "## Mood Score", "text": "..."}
  },
  "attachments_processed": [
    {"filename": "report.pdf", "size_bytes": 128432, "content_type": "application/pdf", "source": "base64"}
  ],
  "references": {
    "knowledge": [
      {"title": "AI Ethics Guide", "rag_name": "ethics_docs", "chunk_id": "ethics_001",
       "category": "AI", "snippet": "...", "similarity_prompt": 0.82, "similarity_response": 0.91}
    ],
    "page_index": [
      {"title": "Ch.1", "rag_name": "guide_pages", "page_id": "p001",
       "summary": "Intro to system", "category": "Manual"}
    ],
    "web": {
      "engine": "OpenAI", "model": "gpt-4.1-mini",
      "search_text": "AI ethics 2026", "duration_sec": 2.3,
      "urls": [{"title": "NYT: AI Ethics", "url": "https://...", "date": "2026-03-01"}]
    },
    "user_memory": [{"log": "...", "similarity_response": 0.62}]
  }
}
```

> `response` は**保存された「記録上の答え」**です。AFTER フェーズはストリームを流し終えた後に走るため、
> `MERGE: "REPLACE"` の SKILL（`refine_expression` など）が書き換えた本文や引用マーカーの注入結果を含むために、
> 実行後に保存済みのターンを読み戻して返しています。
>
> `MERGE: "APPEND"` の SKILL 出力は `response.text` には入れず、`skills` に入ります（メモリ・ダイジェスト・
> アナリティクスが「エージェント自身の発言」と誤読しないため）。画面と同じ表示が欲しいときは `response_display` を使ってください。
>
> 回答の下に出す参照の節（`## Reference Info` / `## Reference Knowledge`）も同じ理由で `response` に入れず、`ref_sections` に入ります（無ければ空文字）。`response` に残るのは本文中の `[1]` などの引用マーカーだけです。`response_display` は「本文 → 参照の節 → APPEND の SKILL」の順に連結したものです。
>
> 存在しない SKILL 名を `skills` / `skill` に渡した場合は `skills_ignored` に配列で返ります（渡していなければキー自体が出ません）。`personas` / `books` も同じく `personas_ignored` / `books_ignored` で返ります。
>
> `seq` / `sub_seq` は記録上の答えが保存された位置です（`memory_save=false` のときは `null`）。`POST /feedback` や `/sessions/{id}/turns/{seq}/...` に使います。`answers` にはそのターンの回答が全部入ります（複数ペルソナやチェーンでは複数件。各件に `sub_seq` / `name` / `persona_name` / `response` / `response_display` / `images`）。

> `attachments_processed` はリクエストに添付が無ければ空配列（`[]`）です。
>
> `references` はこのターンでエージェントが参照した情報源をまとめたビューです。RAG に触れなかった場合は空配列 / 空オブジェクト。似度スコア（`similarity_response`）が付いている項目はデモUIのReferencesドロワーでランクに応じた強調表示（strong/medium/mild）に使えます。

### 添付ファイル（`attachments` / `attachment_urls` / `/run_multipart`）

WebUI と同じ経路（`DigiMatsuExecute_Practice` の `in_contents=`）で LLM に文脈として添付ファイルを渡せます。3つの受け口があり、いずれも混在させて1リクエストで送れます。

| 受け口 | 送信先 | 形式 | 用途 |
|--------|--------|------|------|
| `attachments` | `POST /run` | JSON 内に base64 で同梱 | 小～中サイズ（<25MB/ファイル）、シンプルな JSON クライアント向け |
| `files` (UploadFile) | `POST /run_multipart` | `multipart/form-data` | 大きめのファイル、フォームベースクライアント、base64 化を避けたい場合 |
| `attachment_urls` | `POST /run` / `POST /run_multipart` | URL のリスト | サーバ側で fetch（`DigiM_UrlFetch`） |

**共通のふるまい**:

- 1リクエストあたり **最大20ファイル / 1ファイルあたり最大25MB**（JSON経路）
- ファイル名はパストラバーサル対策で basename に正規化（`../evil/../etc/passwd` → `passwd`）
- 同一リクエスト内の同名ファイルは自動で `report (1).pdf` `(2)...` とサフィックス付与
- 一時保存先: `TEMP_FOLDER/api/<uuid-16>/`（リクエストごとに独立、WebUI の保存先と分離）
- レスポンスの `attachments_processed` に受理されたファイル名・サイズ・出所 (`base64` / `multipart` / `url` / `user_input_url`) が返る
- 読み取れる形式は WebUI の添付と同じ：テキスト（txt / md / csv / json / vtt）、HTML（本文と表だけを取り出す）、PDF / docx / pptx / xlsx、画像、mp3、プログラム・設定ファイル（py / js / ts / java / go / sql / yaml など。コードブロックとして渡し、ipynb はセルだけを取り出す。一覧は `DigiM_Util.CODE_FILE_EXTS`）

**`fetch_urls_from_input`（WebUI パリティ）**:

`true` にすると、`user_input` 内に含まれる `http(s)://...` を自動抽出して fetch し添付します（WebUI の [URL自動取得（添付ファイル化）](#url自動取得添付ファイル化) と同じ挙動）。

**Attachment 個別スキーマ (`attachments[]`)**:

| フィールド | 必須 | 説明 |
|-----------|------|------|
| `filename` | ○ | 表示・保存名。basename のみ使用（パス区切り除去） |
| `content_base64` | ○ | ファイル内容の標準 base64（`data:` プレフィックス無し） |
| `content_type` | | 情報用。下流の処理は拡張子から推定 |

### セッションサマリー API（`/sessions/{id}/summary` / `/session_summary_presets`）

WebUI と同じ状態 (`status.yaml`) を API 経由で参照・変更できます。詳細な機能説明は [セッションサマリー](#セッションサマリーユーザー定義のセッション状態文書) を参照。

**GET `/sessions/{session_id}/summary` — 現在の状態を取得**

```bash
curl -s http://localhost:8899/sessions/API20260702_XXX/summary
```

レスポンス:
```json
{
  "session_id": "API20260702_XXX",
  "enabled":    true,
  "template":   "## 顧客\n- 会社名:\n- 担当者:\n\n## 課題\n-",
  "content":    "## 顧客\n- 会社名: ABC商事\n- 担当者: 田中さん\n\n## 課題\n- 業務効率化",
  "updated_at": "2026-07-02 14:32:11"
}
```

- `enabled` — 有効/無効
- `template` — 現在保存されているテンプレート
- `content` — LLM が対話ごとに更新した最新のサマリー本文
- `updated_at` — content の最終更新時刻

**POST `/sessions/{session_id}/summary` — 設定を変更**

`enabled` / `template` それぞれ `Optional`。片方だけ送れば他方は保持されます。

```bash
# プリセットの「顧客ヒアリング」テンプレートを適用し、機能を有効化
curl -X POST http://localhost:8899/sessions/API20260702_XXX/summary \
  -H "Content-Type: application/json" \
  -d '{
    "enabled": true,
    "template": "## 顧客情報\n- 会社名:\n- 担当者:\n\n## 課題\n-\n\n## 次のアクション\n-"
  }'

# 途中で一時的に無効化（template は保持）
curl -X POST http://localhost:8899/sessions/API20260702_XXX/summary \
  -H "Content-Type: application/json" \
  -d '{"enabled": false}'
```

> `content` はここでは変更できません（バックグラウンドの自動更新が所有）。テンプレートを変えれば次のターン以降で LLM が新テンプレートに沿って本文を再生成します。

**GET `/session_summary_presets` — プリセット一覧**

```bash
curl -s http://localhost:8899/session_summary_presets
```

レスポンス:
```json
{
  "presets": [
    {"name": "None",       "description": "空のテンプレート...",  "template": ""},
    {"name": "顧客ヒアリング", "description": "顧客ヒアリング用...", "template": "## 顧客情報\n- ..."},
    {"name": "課題整理",    "description": "問題解決系...",       "template": "## 現状\n- ..."},
    {"name": "進捗管理",    "description": "プロジェクト...",     "template": "..."},
    {"name": "タスク管理",  "description": "TODO 抽出用...",     "template": "..."},
    {"name": "会議メモ",    "description": "会議録形式...",       "template": "..."},
    {"name": "研究ログ",    "description": "研究 / 調査系...",   "template": "..."}
  ]
}
```

プリセットの追加・編集は [`user/common/mst/session_summary_presets.json`](user/common/mst/session_summary_presets.json) を編集するだけです（サーバ再起動不要、次回 API 呼び出し時に反映）。

**インライン指定（`/run` 経由でワンショット有効化）**

`/run` の payload に `session_summary_enabled` / `session_summary_template` を含めれば、その同じターンから機能が有効化されます。stateless クライアント（LINE bot 等）向け:

```bash
curl -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "DEMO"},
    "user_info":    {"USER_ID": "DemoUser"},
    "user_input":   "ABC商事の田中さんと打ち合わせ。金額は100万円。",
    "agent_file":   "agent_10Sample.json",
    "session_summary_enabled": true,
    "session_summary_template": "## 顧客\n- 会社名:\n- 担当者:\n\n## 金額\n-"
  }'
```

初回リクエストで `status.yaml` に保存され、以降のターンでは自動注入 + 自動更新が働きます。

### 実行例

```bash
# ヘルスチェック
curl -s http://localhost:8899/health

# エージェント一覧
curl -s http://localhost:8899/agents | python3 -m json.tool --no-ensure-ascii

# メッセージ送信（新規セッション）
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "TestUser", "USER_DATA": {}},
    "session_id": "API_TEST_001",
    "user_input": "こんにちは、自己紹介してください。",
    "agent_file": "agent_10Sample.json"
  }' | python3 -m json.tool --no-ensure-ascii

# 同じセッションで会話を継続
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "TestUser", "USER_DATA": {}},
    "session_id": "API_TEST_001",
    "user_input": "AIの未来について教えて",
    "agent_file": "agent_10Sample.json"
  }' | python3 -m json.tool --no-ensure-ascii

# エンジンを指定して実行
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "TestUser", "USER_DATA": {}},
    "session_id": "API_TEST_002",
    "user_input": "量子コンピュータについて教えて",
    "agent_file": "agent_10Sample.json",
    "engine": "Gemini-3.5-Flash"
  }' | python3 -m json.tool --no-ensure-ascii

# 全パラメータをデフォルト状態で明示指定して実行
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "TestUser", "USER_DATA": {}},
    "session_id": "API_TEST_001",
    "user_input": "こんにちは",
    "agent_file": "agent_10Sample.json",
    "engine": "",
    "situation": {"TIME": "", "SITUATION": ""},
    "stream_mode": true,
    "save_digest": true,
    "memory_use": true,
    "magic_word_use": false,
    "meta_search": true,
    "rag_query_gene": true,
    "web_search": false,
    "web_search_engine": "OpenAI",
    "web_search_guardrail": true,
    "thinking_mode": false,
    "max_thinking_turns": 1,
    "insert_citations": true,
    "cite_knowledge": false,
    "diagram_mode": false,
    "emphasis_mode": false
  }' | python3 -m json.tool --no-ensure-ascii

# 軽量実行（RAGクエリ生成OFF + メタ検索OFF）
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "TestUser", "USER_DATA": {}},
    "session_id": "API_TEST_003",
    "user_input": "こんにちは",
    "agent_file": "agent_10Sample.json",
    "rag_query_gene": false,
    "meta_search": false
  }' | python3 -m json.tool --no-ensure-ascii

# 会話履歴なし（単発質問モード）
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "TestUser", "USER_DATA": {}},
    "user_input": "自己紹介してください",
    "agent_file": "agent_10Sample.json",
    "memory_use": false,
    "save_digest": false
  }' | python3 -m json.tool --no-ensure-ascii

# ユーザーメモリを明示的に有効化（Persona+Historyのみ使う例）
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "USER0001", "USER_DATA": {}},
    "user_input": "最近の私の関心を踏まえて提案して",
    "agent_file": "agent_10Sample.json",
    "user_memory_layers": ["persona", "history"]
  }' | python3 -m json.tool --no-ensure-ascii

# ユーザーメモリを明示的に無効化（user_memory=false で全Off）
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "USER0001", "USER_DATA": {}},
    "user_input": "一般的な観点で説明して",
    "agent_file": "agent_10Sample.json",
    "user_memory": false
  }' | python3 -m json.tool --no-ensure-ascii

# セッション一覧（ユーザーで絞り込み）
curl -s "http://localhost:8899/sessions?user_id=TestUser" | python3 -m json.tool --no-ensure-ascii

# セッション履歴
curl -s http://localhost:8899/sessions/API_TEST_001 | python3 -m json.tool --no-ensure-ascii

# セッションサマリーの状態を取得
curl -s http://localhost:8899/sessions/API_TEST_001/summary | python3 -m json.tool --no-ensure-ascii

# セッションサマリーのプリセット一覧を取得
curl -s http://localhost:8899/session_summary_presets | python3 -m json.tool --no-ensure-ascii

# セッションサマリーを有効化 + テンプレート設定
curl -s -X POST http://localhost:8899/sessions/API_TEST_001/summary \
  -H "Content-Type: application/json" \
  -d '{
    "enabled": true,
    "template": "## 顧客情報\n- 会社名:\n- 担当者:\n\n## 課題\n-\n\n## 次のアクション\n-"
  }' | python3 -m json.tool --no-ensure-ascii

# インライン指定でサマリー有効化 + 対話（初回リクエストで status.yaml に保存される）
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "TestUser", "USER_DATA": {}},
    "user_input": "ABC商事の田中さんとの案件について、金額は100万円",
    "agent_file": "agent_10Sample.json",
    "session_summary_enabled": true,
    "session_summary_template": "## 顧客\n- 会社名:\n- 担当者:\n\n## 金額\n-"
  }' | python3 -m json.tool --no-ensure-ascii

# エンジン一覧（エージェントが選択可能なLLM/IMAGEGENエンジン）
curl -s http://localhost:8899/agents/agent_10Sample.json/engines | python3 -m json.tool --no-ensure-ascii

# Web検索エンジン一覧
curl -s http://localhost:8899/web_search_engines | python3 -m json.tool --no-ensure-ascii

# フィードバック設定の確認（エージェントが受け付けるフィードバック項目・カテゴリ一覧）
curl -s http://localhost:8899/agents/agent_10Sample.json/feedback | python3 -m json.tool --no-ensure-ascii

# フィードバック送信（seq=1, sub_seq=1 の会話に対してフィードバック）
curl -s -X POST http://localhost:8899/feedback \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "API_TEST_001",
    "agent_file": "agent_10Sample.json",
    "seq": "1",
    "sub_seq": "1",
    "feedbacks": {
      "name": "Feedback",
      "memo": {"visible": true, "flg": true, "memo": "参考になった", "category": "AI"}
    }
  }' | python3 -m json.tool --no-ensure-ascii

# 添付ファイル付き実行（base64 で JSON に同梱 → POST /run）
B64=$(base64 -w0 report.pdf)
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "TestUser", "USER_DATA": {}},
    "session_id": "API_TEST_ATTACH_001",
    "user_input": "この報告書を要約してください",
    "agent_file": "agent_10Sample.json",
    "attachments": [
      {"filename": "report.pdf", "content_base64": "'"$B64"'", "content_type": "application/pdf"}
    ]
  }' | python3 -m json.tool --no-ensure-ascii

# 添付ファイル付き実行（multipart/form-data → POST /run_multipart）
curl -s -X POST http://localhost:8899/run_multipart \
  -F 'data={"service_info":{"SERVICE_ID":"API_TEST","SERVICE_DATA":{}},"user_info":{"USER_ID":"TestUser","USER_DATA":{}},"session_id":"API_TEST_ATTACH_002","user_input":"この2ファイルを比較して","agent_file":"agent_10Sample.json"};type=application/json' \
  -F 'files=@report.pdf' \
  -F 'files=@sales.csv' | python3 -m json.tool --no-ensure-ascii

# 添付URL（サーバ側で fetch → 添付として渡す）
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "TestUser", "USER_DATA": {}},
    "session_id": "API_TEST_ATTACH_003",
    "user_input": "このページの要旨を教えて",
    "agent_file": "agent_10Sample.json",
    "attachment_urls": ["https://example.com/spec.html"]
  }' | python3 -m json.tool --no-ensure-ascii

# user_input 内の URL を自動 fetch（WebUI パリティ）
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "TestUser", "USER_DATA": {}},
    "session_id": "API_TEST_ATTACH_004",
    "user_input": "https://example.com/blog を読んで要点を挙げて",
    "agent_file": "agent_10Sample.json",
    "fetch_urls_from_input": true
  }' | python3 -m json.tool --no-ensure-ascii
```

> HTTPS 環境では `http://localhost:8899` を `https://your-domain.com/api` に読み替えてください。LLM 実行は 10〜30 秒かかるため、タイムアウトに注意してください。

### LINE 連携での利用例

LINE Messaging API のWebhookからの呼び出しイメージです。

```python
# LINE Webhook → FastAPI 呼び出し例
import requests

def handle_line_message(line_user_id, message_text):
    response = requests.post("https://your-domain.com/api/run", json={
        "service_info": {"SERVICE_ID": "LINE", "SERVICE_DATA": {}},
        "user_info": {"USER_ID": line_user_id, "USER_DATA": {}},
        "session_id": line_user_id,  # LINE ユーザーIDをセッションIDに
        "user_input": message_text,
        "agent_file": "agent_10Sample.json"
    }, timeout=120)
    return response.json()["response"]
```

`session_id` に LINE ユーザーID を指定することで、同一ユーザーとの会話が自動的に継続されます。
