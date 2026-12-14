# Knowledge Graph Authoring Guide

A guide to **designing and writing by hand** the knowledge graphs used by DigitalMATSUMOTO's graph RAG (`RETRIEVER: "Graph"`). Every example uses the bundled sample agent **Hideto Komakino (`agent_10Sample.json` / `Sample01_Relations`)**.

For the graph RAG settings themselves (`rags.json`, the KNOWLEDGE / BOOK search policy, visualisation), see [Graph RAG (graph type) in the README](../README.en.md#graph-rag-graph-type). This guide focuses on one question: what shape of graph actually lets retrieval find what you need.

---

## 1. The big picture: where a graph comes from

A graph is saved as `user/common/rag/graph/<folder>/graph.json` and holds **only entities (nodes) and predicate edges** — no body text (that lives on the Vector RAG side). There are three ways to build one.

| Route | Input | LLM | Best for |
|---|---|---|---|
| **Hand-written graph column** (this guide) | Triples written as JSON on each Notion row | No | Getting facts in exactly, cheaply, and in the shape you designed |
| CSV column mapping (Lane A) | A ledger CSV (one row = one entity) + `mapping.json` | No | You already have a roster whose columns are the relations |
| LLM extraction from text (Lane B) | Free text | Yes | You only have prose and no time to write triples |

When ingesting from Notion, **each row uses its hand-written graph column if it is valid, and falls back to LLM extraction of the text column if the graph column is empty or broken**. Hand-written rows are recorded as `lane=STRUCTURED`, extracted rows as `lane=TEXT`, and when the same property collides **the hand-written value always wins**. You can let the LLM do everything first and then replace the important rows by hand.

`rags.json` example (a Notion DB with a "テキスト" text column and a "ナレッジグラフ" graph column):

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
        "create_date": {"タイムスタンプ": "date"},
        "graph_json":  {"ナレッジグラフ": "rich_text"},
        "key_text":    [{"テキスト": "rich_text"}],
        "value_text":  {"テキスト": "rich_text"},
        "category":    {"対象": "select"}
    },
    "chk_dict": {"確定Chk": true, "GraphChk": false},
    "date_dict": {},
    "category_dict": {},
    "fin_flg": {"GraphChk": true}
}
```

- `graph_json` — the hand-written graph column. Rows where it parses never call the LLM
- `value_text` — only rows whose graph column is empty or invalid send this column to LLM extraction. **Do not point `value_text` at the graph column**, or the LLM will re-read your JSON as prose
- `create_date` — becomes the "as of" date (`as_of`) of edges and properties. When the same property comes from several rows, the newer one wins. Omit the key and the ingestion date is used
- `category` — becomes the `domains` of the edges created from that row

---

## 2. Graph column format

Write one JSON object per row (one fact).

```json
{
  "triples": [
    {"subject": "subject", "subject_type": "type", "relation": "predicate", "object": "object", "object_type": "type", "props": {"key": "value"}}
  ],
  "node_props": [
    {"entity": "node", "key": "property", "value": "value"}
  ]
}
```

| Field | Meaning |
|---|---|
| `triples` | Edges (subject → predicate → object). Subjects and objects become nodes if they do not exist yet |
| `subject_type` / `object_type` | Node type (`人物` / `組織` / `場所` …). **The first type a node gets is kept**. Types are not used to start a search (→ section 4) |
| `props` | Properties on the edge (period, role, rating …) |
| `node_props` | Properties on a node (birthday, height, title …) |

**A row is used only if** (otherwise it falls back to LLM extraction):

- It parses as JSON (a surrounding ` ```json ` fence is fine)
- `triples` or `node_props` has at least one usable item
- A triple has non-empty `subject`, `relation` and `object` (a triple missing one is dropped on its own)
- A node_prop has non-empty `entity` and `key`

> **Pasting into Notion**: half-width spaces inside values can be wrapped into line breaks during the paste. A line break breaks the JSON and the row silently falls back to LLM extraction. Write `"バー Cielo"` as `"バー\u0020Cielo"` — the `\u0020` escape turns back into a normal space when the row is read.

---

## 3. What becomes a node, what becomes a property

| Make it a node | Make it a property (`props` / `node_props`) |
|---|---|
| Things that can relate to other things, or that someone could ask about | Numbers, dates, titles, short descriptions |
| People, organisations, places, works, events, themes | Height, birthday, role, period, rating |

**Example**: "Meeting my stepfather" (1994/11/3) in Sample02_Experience

> My mother remarried and my surname became Komakino. Her husband, Shingo Komakino, ran a bar of his own; when we first met he slapped my shoulder instead of shaking hands.

```json
{
  "triples": [
    {"subject": "駒木乃佳代", "subject_type": "人物", "relation": "再婚する", "object": "駒木乃真吾", "object_type": "人物", "props": {"時期": "1994年11月"}},
    {"subject": "駒木乃真吾", "subject_type": "人物", "relation": "経営する", "object": "バー Cielo", "object_type": "組織"},
    {"subject": "駒木乃英人", "subject_type": "人物", "relation": "継子である", "object": "駒木乃真吾", "object_type": "人物"}
  ],
  "node_props": [
    {"entity": "駒木乃英人", "key": "姓の変遷", "value": "佐野 → 駒木乃（1994年、母の再婚による）"}
  ]
}
```

(The sample data is Japanese, so node names and values stay in Japanese: 駒木乃佳代 = his mother Kayo, 駒木乃真吾 = stepfather Shingo, バー Cielo = Bar Cielo.)

- "Bar Cielo" connects to other rows (regulars, events), so it is a node
- "November 1994" is never asked about on its own, so it goes into the edge's `props`
- How his surname changed has nothing to connect to, so it goes into `node_props`

**Avoid**: `{"subject": "駒木乃英人", "relation": "身長", "object": "176cm"}`. It only adds a leaf node "176cm" that connects to nothing. Write `{"entity": "駒木乃英人", "key": "身長", "value": "176cm"}` in `node_props` instead.

---

## 4. Design backwards from how retrieval works

Graph retrieval has three properties. Once you know them, the shape to write mostly follows.

### 4.1 The only way in is a node name (or alias) appearing in the question

A node becomes a starting point (a seed) when **its name or one of its aliases appears verbatim in the question**. `subject_type` / `object_type` play no part in choosing seeds.

```text
❌ Only giving 東京 (Tokyo) and ブエノスアイレス (Buenos Aires) object_type "場所" (place)
   → "Where has Komakino lived?" finds no node called "place", so nothing is reachable

✅ Connect Tokyo and Buenos Aires to a "居住地" (place of residence) node
   → wording in the question such as "lived" is caught by aliases (section 5)
```

**Make shared factors (themes, outlets, genres) real nodes, not types.**

### 4.2 Retrieval walks two hops, and each node has an edge cap

These come from the search policy on the agent's KNOWLEDGE / BOOK entry.

| Key | Meaning | Effect |
|---|---|---|
| `HOPS` | How many hops from a seed to walk | 2 means seed → neighbour → its neighbour |
| `FANOUT_LIMIT` | Max edges followed out of one node | The rest are dropped |
| `EDGE_LIMIT` | Max edges collected per search | Stops once reached |

Hang 100 edges off one protagonist and, with `FANOUT_LIMIT: 40`, 60 are thrown away on every search. Which ones survive depends on edge weight and date — and if every edge was ingested on the same day, **it is effectively down to ingestion order**.

### 4.3 Use three layers: domain → subcategory → concrete item

Instead of linking the protagonist straight to every concrete item, put a shared factor in between.

```text
駒木乃英人 ─[関心を持つ]→ 取材テーマ ←[属する]─ 移民・難民 ←[分類される]─ ザアタリ難民キャンプ {駒木乃の関わり: 現地取材}
                                     ←[属する]─ 労働       ←[分類される]─ 名前のない働き手たち {駒木乃の関わり: 記事}
```

(取材テーマ = reporting themes, 移民・難民 = migrants & refugees, 労働 = labour, ザアタリ難民キャンプ = Zaatari refugee camp, 名前のない働き手たち = the article "Nameless workers".)

- **Seed is a concrete item** ("Zaatari refugee camp"): one hop reaches "migrants & refugees", two hops list the other places reported on under that theme
- **Seed is a subcategory** ("Where did he report on migrants & refugees?"): one hop lists every place
- **Seed is the protagonist** ("What are Komakino's reporting themes?"): one hop reaches "reporting themes", two hops list the themes. You get a **table of contents** rather than details, and it stays well under the edge caps

Stop at three layers. With `HOPS: 2`, a concrete item reaches its siblings exactly; a fourth layer puts them out of reach.

As a graph column, one row might read:

```json
{
  "triples": [
    {"subject": "ザアタリ難民キャンプ", "subject_type": "場所", "relation": "分類される", "object": "移民・難民", "object_type": "カテゴリ", "props": {"駒木乃の関わり": "現地取材"}},
    {"subject": "移民・難民", "subject_type": "カテゴリ", "relation": "属する", "object": "取材テーマ", "object_type": "領域"},
    {"subject": "駒木乃英人", "subject_type": "人物", "relation": "関心を持つ", "object": "取材テーマ", "object_type": "領域"}
  ]
}
```

It is fine to repeat the second and third "structure" edges on every row under the same domain. Identical edges merge into one; only the list of rows they came from grows. Writing them on each row also means the structure survives if one row is later excluded from ingestion.

### 4.4 Depth comes from real links across domains

A hierarchy alone is just a tree. The depth that makes a graph useful comes from facts that join different domains.

**Example**: "Grandfather's tango shoes" in Sample03_Impressions and "Learning the ocho from grandfather" in Sample02_Experience

```json
{
  "triples": [
    {"subject": "エドゥアルド・アヤラ", "subject_type": "人物", "relation": "教える", "object": "オチョ", "object_type": "技能", "props": {"時期": "1990年", "場所": "畳の上"}},
    {"subject": "駒木乃英人", "subject_type": "人物", "relation": "習う", "object": "オチョ", "object_type": "技能", "props": {"年齢": "4歳"}},
    {"subject": "オチョ", "subject_type": "技能", "relation": "分類される", "object": "タンゴのステップ", "object_type": "カテゴリ"}
  ],
  "node_props": [
    {"entity": "駒木乃英人", "key": "ペンネームの由来", "value": "祖父に教わった8の字のステップ「オチョ」"}
  ]
}
```

"Family (grandfather Eduardo Ayala)" and "work (the pen name Eight)" now meet at "ocho", so "Where does the pen name come from?" reaches the grandfather, and "Tell me about his grandfather" reaches his work, both within two hops.

Adding general-knowledge facts ("Zaatari refugee camp is in Jordan") helps too — but **only facts that are certainly true**, and about the person themselves, only what the source material actually says.

---

## 5. Keep names, predicates and property keys consistent

### Name nodes with the words users actually type

Seeds are chosen by substring match, so an administrative name like "preference category: visual works" never becomes a seed. Choose words that appear in questions as-is: "取材テーマ" (reporting themes), "媒体" (outlets), "家族" (family).

Spelling variants ("エイト", "Eight", "英人") should not become separate nodes — merge them into one node with `aliases` in `dictionary.json` (section 6).

> **Very short aliases misfire.** Matching is by substring, so a one- or two-character alias hits unrelated questions. The sample's `"母": "駒木乃佳代"` ("mother") also matches words like 母国 ("home country") and 分母 ("denominator"), and `"自分": "駒木乃英人"` ("myself") turns questions like "I want to look it up myself" into a seed. In real use, prefer longer aliases such as "駒木乃の母" ("Komakino's mother").

### Fix a small set of predicates

| Predicate | Use for |
|---|---|
| `分類される` (is classified as) | concrete item → subcategory ("a kind of") |
| `属する` (belongs to) | subcategory → domain ("part of") |
| `関心を持つ` (is interested in) | protagonist → domain |
| Concrete verbs | `取材する` (reports on), `寄稿する` (writes for), `教える` (teaches), `経営する` (runs) — the fact itself |

- Avoid vague predicates like "関連" (related). The LLM cannot tell what connects to what
- Do not multiply synonyms: if `好む` / `好き` / `選好する` / `支持する` ("likes / is fond of / prefers / supports") all appear, they can no longer be read as the same kind of relation

### Express ratings and strength as a props value, not a predicate

```json
{"subject": "季刊SOIL", "relation": "分類される", "object": "寄稿先", "props": {"駒木乃の評価": "最も書きやすい"}}
```

(季刊SOIL = the quarterly SOIL, 寄稿先 = outlets he writes for, 駒木乃の評価 = Komakino's rating, 最も書きやすい = easiest to write for.) Rather than splitting predicates into "likes most / especially likes / likes", pick one key (`駒木乃の評価`) and vary the value; it stays readable across the whole graph later.

### Watch out for self-loops

An edge whose subject and object resolve to the same node through aliases is **dropped at ingestion**.

```text
❌ {"subject": "Eight", "relation": "呼ばれる", "object": "駒木乃英人"}
   → "Eight" is an alias of 駒木乃英人, so this is an edge from a node to itself and is dropped
✅ Put nicknames in dictionary.json aliases, or in node_props:
   {"entity": "駒木乃英人", "key": "ペンネーム", "value": "Eight"}
```

---

## 6. dictionary.json (aliases, seeds, property notes)

A settings file placed in the graph folder (next to `graph.json`). It is read both at ingestion and at search time. The sample is `user/common/rag/graph/Sample01_Relations/dictionary.json`.

```json
{
    "aliases": {
        "エイト": "駒木乃英人",
        "Eight": "駒木乃英人",
        "英人": "駒木乃英人",
        "祖父アヤラ": "エドゥアルド・アヤラ",
        "継父": "駒木乃真吾",
        "シエロ": "バー Cielo",
        "ATLAS": "ATLAS日本版"
    },
    "seeds": [
        {"name": "駒木乃英人", "type": "人物", "aliases": ["エイト", "Eight", "英人"], "domains": ["家族", "仕事", "ルーツ"]}
    ],
    "prop_schema": {
        "役割": {"description": "そのエンティティの立場・肩書き"}
    }
}
```

| Key | At ingestion | At search |
|---|---|---|
| `aliases` | Names written in the graph column are mapped to the canonical name (writing "継父" / stepfather still lands on the 駒木乃真吾 node) | An alias in the question makes the canonical node a seed |
| `seeds` | While the graph is still empty, these nodes are created unconditionally (with type, aliases and domains) | — |
| `prop_schema` | Notes on what each property key means (for people and agents) | — |

Delete Graph DB removes only `graph.json`; `dictionary.json` stays.

---

## 7. Ingesting and rebuilding

### Ingesting from Notion

1. Add a `rags.json` entry like the one in section 1
2. Tick `確定Chk` on the rows to include (only rows matching `chk_dict` are ingested)
3. Press **Update RAG Data** in the WebUI
4. Ingested rows get `GraphChk` ticked as `fin_flg` says, and are skipped from then on

### "I fixed the graph column but nothing changed"

**A page that has already been ingested is skipped, even if you rewrite its graph column**, because its page ID is already recorded on the graph's edges. To rebuild:

1. Delete the graph's `graph.json` with **Delete Graph DB** in the WebUI
2. **Untick `GraphChk` on every row** in Notion
3. Press **Update RAG Data**

### Excel editing is for trying things out

From the graph screen in Knowledge Explorer you can download nodes and edges as Excel, edit them, and upload to apply. It is handy for adding a shared factor and checking whether retrieval improves. But a rebuild using the steps above **discards Excel edits**. Write the changes that worked back into the Notion graph column, which is the source of truth.

### Building from CSV (Lane A)

With a ledger CSV and `mapping.json`, one command rebuilds the whole graph every time (no LLM).

```bash
python3 DigiM_GraphBuilder.py user/common/rag/graph/Sample01_Relations
```

### Pasting a graph column into Notion in bulk

- Sort the Notion table by **ID ascending** before pasting. If the source CSV's row order differs from Notion's, graphs end up on the wrong rows
- After pasting, open a few rows and check that the text and graph columns describe the same fact

---

## 8. Common mistakes

| Symptom | Cause | Fix |
|---|---|---|
| One row was LLM-extracted instead | A half-width space in a value turned into a line break and broke the JSON | Write spaces as `\u0020` (section 2) |
| A fact from another row is in the graph | The graph column was pasted by row position | Re-paste matched by ID (section 7) |
| Asking about "outlets" or "reporting themes" returns nothing | Things were classified only by type (`object_type`), so no node has that name | Make the shared factor a real node (4.1) |
| Questions about the protagonist return loosely related edges | Edges pile up on the protagonist and get cut by the cap | Split the hub with three layers (4.3) |
| Editing the graph column changes nothing | Already-ingested pages are skipped | Delete `graph.json`, untick `GraphChk`, ingest again (section 7) |
| Naming a domain in the question lowers the ranking | The search policy's `DOMAIN_BONUS` is below 1 (it multiplies, so it becomes a penalty) | Set it to 1 or more (the sample uses `1.3`) |
| Every property has the same "as of" date | `create_date` is not mapped, so the ingestion date is used | Add a timestamp column in Notion and map it in `item_dict.create_date` |
| An edge is never created | Subject and object resolve to the same node via aliases (self-loop) | Put nicknames in `aliases` or `node_props` (section 5) |

---

## 9. Checking the graph you wrote

### Look at its shape

The graph screen in Knowledge Explorer shows node and edge counts and the highest-degree nodes. The graph is in a retrieval-friendly shape when:

- The highest-degree nodes are domains and subcategories, not the protagonist
- No node has far more edges than the search policy's `FANOUT_LIMIT`
- There are no isolated nodes connected to nothing

### Run an actual search

With the same search policy as the agent, you can see which nodes a question seeds and which edges come back (no LLM call).

```python
import DigiM_Graph as dmg

policy = {"HOPS": 2, "EDGE_LIMIT": 30, "FANOUT_LIMIT": 5, "DOMAIN_BONUS": 1.3}  # same as agent_10Sample
r = dmg.search_graph("移民・難民の取材で関わった場所は？",
                     "user/common/rag/graph/Sample01_Relations/", policy)
G, N = r["graph"], r["graph"]["nodes"]
print("seeds:", [N[s]["name"] for s in r["seeds"]])
for ei, hop, kind in r["selected"]:
    e = G["edges"][ei]
    print(hop, kind, N[e["source"]]["name"], f"-[{e['relation']}]->", N[e["target"]]["name"])
```

- **No seeds** → the question's words are neither a node name nor an alias (4.1 / section 6)
- **The node you want is missing** → it is three or more hops away, or a hub on the way cut it off (4.2 / 4.3)
- **Mostly loosely related edges** → the seed itself is a hub (4.3)

Running this check every time you rewrite the graph column catches "I wrote it but it never comes back" early.

---

## Appendix 1. Examples

Twelve common patterns, plus the one-line form for pasting into Notion at the end, taken from the source data of the bundled sample **駒木乃英人** (the CSVs such as `Sample02_Experience`, and `agent_10Sample.json`). They show how the rules in the chapters above (node or property, the three layers, consistent predicates and keys) apply to real rows.

- The JSON is pretty-printed for reading. When pasting into Notion, put it on one line as in "One line for pasting into Notion" at the end
- **Reached by this question** is the result of the search in section 9 on a graph holding all twelve examples (both on its own and added to the sample `Sample01_Relations`), with the same search policy as `agent_10Sample` (`HOPS: 2` / `EDGE_LIMIT: 30` / `FANOUT_LIMIT: 5` / `PROPS_LIMIT: 5`)
- Every fact written here is in the sample's source data. The data is Japanese, so names and values stay in Japanese

| Example | Pattern | Use it for |
|---|---|---|
| A-1 | Profile (a row of mostly properties) | Basic facts about the person, such as birthday and height |
| A-2 | Family and relationships (keep one direction) | Relationships with family and acquaintances |
| A-3 | Career and affiliation (period and role in props) | Employers and affiliations, with the period |
| A-4 | Events (make the event a node and gather everyone on it) | Events involving a date, a place and several people |
| A-5 | Works and articles (connect to the outlet and the theme) | Articles, works and other output |
| A-6 | Likes and ratings (three layers, rating as a props value) | Likes and dislikes, what was kept up or given up |
| A-7 | Ways of working (leave the opinion text to Vector) | Ways of thinking, ways of working, policies |
| A-8 | Places (add facts that are certainly true) | Place names and sites |
| A-9 | Information that changes over time (the newer row wins) | Information that changes later, such as a title or a status |
| A-10 | What he turned down or gave up (write what happened) | What was turned down, given up or not done |
| A-11 | Rows about someone else (a shop or an organisation) | About something other than the protagonist (the family bar, an organisation covered) |
| A-12 | Aliases and spelling variants (resolve them in dictionary.json) | Short names, nicknames, pen names |
| A-13 | One line for pasting into Notion | Every example, when it is pasted |

### A-1. Profile (a row of mostly properties)

> **Source**: agent_10Sample's PERSONALITY, and "Born" in Sample02_Experience: born in the old downtown of Tokyo.

```json
{
  "triples": [
    {"subject": "駒木乃英人", "subject_type": "人物", "relation": "生まれる", "object": "東京", "object_type": "場所", "props": {"時期": "1986年5月12日"}}
  ],
  "node_props": [
    {"entity": "駒木乃英人", "key": "生年月日", "value": "1986年5月12日"},
    {"entity": "駒木乃英人", "key": "身長", "value": "176cm"},
    {"entity": "駒木乃英人", "key": "血液型", "value": "O型"}
  ]
}
```

- "Tokyo" connects to other rows, so it is an edge; numbers and short descriptions go into `node_props`
- Use the same property key in every row (do not mix `生年月日` "date of birth" and `誕生日` "birthday"). Note its meaning in `prop_schema` in `dictionary.json`
- A seed node's `node_props` reach the prompt only up to `PROPS_LIMIT` (5 in the sample), **in the order they were first written**. Keep the protagonist's properties to about five, most-asked first, or raise the agent's `PROPS_LIMIT`
- A row is accepted with a single triple, or with `node_props` only, as long as one of them has an item

**Reached by this question**: 「駒木乃さんの身長は？」 → seed 駒木乃英人 → "身長" (height) reaches the prompt as one of his properties

### A-2. Family and relationships (keep one direction)

> **Source**: "Grandparents on my mother's side" in Sample02_Experience: grandfather Genzo Sano and grandmother Ayako came back from Harbin after the war; she had been a young actress in Manchurian films, stage name Ayako Hanabusa. / "Learning where my name came from": the 英 of his name was taken from her stage name.

```json
{
  "triples": [
    {"subject": "佐野源蔵", "subject_type": "人物", "relation": "祖父である", "object": "駒木乃英人", "object_type": "人物", "props": {"続柄": "母方の祖父"}},
    {"subject": "佐野綾子", "subject_type": "人物", "relation": "祖母である", "object": "駒木乃英人", "object_type": "人物", "props": {"続柄": "母方の祖母"}},
    {"subject": "佐野源蔵", "subject_type": "人物", "relation": "結婚する", "object": "佐野綾子", "object_type": "人物"}
  ],
  "node_props": [
    {"entity": "佐野源蔵", "key": "経歴", "value": "ハルビンからの引揚者"},
    {"entity": "佐野綾子", "key": "経歴", "value": "満州映画の若手女優。ハルビンからの引揚者"},
    {"entity": "佐野綾子", "key": "芸名", "value": "英綾子"},
    {"entity": "佐野綾子", "key": "孫の名前との関係", "value": "孫・英人の「英」の字は、この芸名から取られた"}
  ]
}
```

- Pick one direction for a relationship and do not also write the reverse (`孫である` "is the grandchild of"); it would be the same relation twice and use up the edge cap
- Details such as "on the mother's side" go into `props` instead of new predicates
- A background or stage name that belongs to one person goes into `node_props`. Where his name came from concerns him too, but it hangs on the grandmother to respect the property limit (A-1)

**Reached by this question**: 「佐野源蔵はどんな人？」 → seed 佐野源蔵 → 佐野綾子, 駒木乃英人

### A-3. Career and affiliation (period and role in props)

> **Source**: "Joining Hinode Systems" in Sample02_Experience: a mid-sized system developer; he was put in the team for SalesCube, a sales management system. / "Leaving": quit after six years. / "Found out at work": called in by his boss.

```json
{
  "triples": [
    {"subject": "駒木乃英人", "subject_type": "人物", "relation": "勤務する", "object": "日之出システムズ", "object_type": "組織", "props": {"期間": "2013年4月〜2019年3月", "役割": "販売管理システムSalesCubeの開発"}},
    {"subject": "日之出システムズ", "subject_type": "組織", "relation": "開発する", "object": "SalesCube", "object_type": "製品"},
    {"subject": "大槻信也", "subject_type": "人物", "relation": "所属する", "object": "日之出システムズ", "object_type": "組織", "props": {"役割": "駒木乃の元上司"}}
  ],
  "node_props": [
    {"entity": "日之出システムズ", "key": "業種", "value": "中堅のシステム開発会社"}
  ]
}
```

- Do not make joining and leaving two edges; put both into one edge's `期間` (period). With an end date, a past employer is never mistaken for the current one
- Connect a boss or colleague to the same organisation rather than person-to-person; the organisation then reaches everyone. The detail goes into `役割` (role)

**Reached by this question**: 「日之出システムズでは何をしていた？」 → seed 日之出システムズ → 駒木乃英人 (with period and role), SalesCube, 大槻信也

### A-4. Events (make the event a node and gather everyone on it)

> **Source**: "Swept out at Byron Bay" in Sample02_Experience: caught in a rip current while surfing. / "The day after the rescue": Tom only said "next time don't fight the current, swim sideways".

```json
{
  "triples": [
    {"subject": "駒木乃英人", "subject_type": "人物", "relation": "遭う", "object": "オーストラリアでの遭難", "object_type": "出来事", "props": {"時期": "2010年2月"}},
    {"subject": "オーストラリアでの遭難", "subject_type": "出来事", "relation": "起きる", "object": "バイロンベイ", "object_type": "場所"},
    {"subject": "トム・ドハティ", "subject_type": "人物", "relation": "救助に当たる", "object": "オーストラリアでの遭難", "object_type": "出来事", "props": {"役割": "ライフセーバー"}}
  ],
  "node_props": [
    {"entity": "オーストラリアでの遭難", "key": "内容", "value": "サーフィン中に離岸流に流された"},
    {"entity": "トム・ドハティ", "key": "かけられた言葉", "value": "「次は流れに逆らうな、横に泳げ」"}
  ]
}
```

- For an event involving when, where and who, make the event itself a node and connect the people and the place to it. Linking person to person locks the event inside the edge's `props`, where it cannot be walked
- Name the event with words a question would contain ("遭難" = being lost at sea). The sample's `dictionary.json` has the alias `"遭難": "オーストラリアでの遭難"`, so a question saying just "遭難" seeds it

**Reached by this question**: 「遭難したとき誰に助けられた？」 → seed オーストラリアでの遭難（別名「遭難」から） → トム・ドハティ, バイロンベイ

### A-5. Works and articles (connect to the outlet and the theme)

> **Source**: "Thirty-seven seconds a piece" in Sample10_Articles (ATLAS Japan / labour): a long report from a week inside a garment factory in Dhaka, built around worker Rafia demonstrating how long one piece takes.

```json
{
  "triples": [
    {"subject": "一枚三十七秒", "subject_type": "作品", "relation": "掲載される", "object": "ATLAS日本版", "object_type": "媒体", "props": {"掲載日": "2019年12月20日", "形式": "長編ルポ"}},
    {"subject": "一枚三十七秒", "subject_type": "作品", "relation": "分類される", "object": "労働", "object_type": "カテゴリ"},
    {"subject": "労働", "subject_type": "カテゴリ", "relation": "属する", "object": "取材テーマ", "object_type": "領域"},
    {"subject": "一枚三十七秒", "subject_type": "作品", "relation": "舞台とする", "object": "ダッカ", "object_type": "場所"},
    {"subject": "ラフィア・ベグム", "subject_type": "人物", "relation": "登場する", "object": "一枚三十七秒", "object_type": "作品", "props": {"役割": "一枚を仕上げる時間を実演した縫製工"}},
    {"subject": "駒木乃英人", "subject_type": "人物", "relation": "寄稿する", "object": "ATLAS日本版", "object_type": "媒体"}
  ]
}
```

- Do not draw `執筆する` (writes) from the protagonist to every article: with 50 articles, 50 edges pile up on him and most are cut by the cap (4.2)
- Draw one `寄稿する` (contributes to) edge from him to the outlet, written again in every article row; duplicates merge into one (4.3)
- Connect the article to its outlet, theme, setting and the people in it. It is then reached from "the article on Dhaka" and from "the article Rafia appears in"

**Reached by this question**: 「ダッカの縫製工場の記事は？」 → seed ダッカ → 一枚三十七秒, ラフィア・ベグム

### A-6. Likes and ratings (three layers, rating as a props value)

> **Source**: "Quitting" in Sample02_Experience: he left the football club in the end. / "Finding freestyle football": no winning or losing, no coach; he started kicking alone the next day. / "The first trick that connected": the day Around the World went ten in a row.

```json
{
  "triples": [
    {"subject": "フリースタイルフットボール", "subject_type": "活動", "relation": "分類される", "object": "スポーツ", "object_type": "カテゴリ", "props": {"駒木乃の評価": "続けている。勝ち負けも顧問もないところが合う", "始めた時期": "2000年9月"}},
    {"subject": "サッカー部", "subject_type": "組織", "relation": "分類される", "object": "スポーツ", "object_type": "カテゴリ", "props": {"駒木乃の評価": "顧問と合わず、2000年に退部"}},
    {"subject": "スポーツ", "subject_type": "カテゴリ", "relation": "属する", "object": "趣味", "object_type": "領域"},
    {"subject": "駒木乃英人", "subject_type": "人物", "relation": "関心を持つ", "object": "趣味", "object_type": "領域"}
  ],
  "node_props": [
    {"entity": "フリースタイルフットボール", "key": "最初に決まった技", "value": "アラウンド・ザ・ワールド（2001年に10回続いた）"}
  ]
}
```

- Use the three layers protagonist → domain (hobbies) → subcategory (sports) → item (4.3)
- Do not split likes and dislikes into predicates; fix the key `駒木乃の評価` (Komakino's view) and say it in the value. Something he kept and something he quit use the same key (section 5)
- Asked "what are his hobbies?", both he and "hobbies" become seeds, and the items are two hops away

**Reached by this question**: 「駒木乃さんの趣味は？」 → seed 駒木乃英人・趣味 → スポーツ, フリースタイルフットボール

### A-7. Ways of working (leave the opinion text to Vector)

> **Source**: "My first real interview" in Sample02_Experience: on the recording, every question he asked was leading. / "Practising dropping questions": he cut his prepared questions to three; once he stopped filling silences, people started talking on their own.

```json
{
  "triples": [
    {"subject": "質問を三つに絞る", "subject_type": "方法", "relation": "分類される", "object": "取材の方法", "object_type": "カテゴリ", "props": {"駒木乃の評価": "実践している。沈黙を埋めないと相手から話し始める", "始めた時期": "2016年9月"}},
    {"subject": "誘導質問", "subject_type": "方法", "relation": "分類される", "object": "取材の方法", "object_type": "カテゴリ", "props": {"駒木乃の評価": "避けている。最初の取材で、自分の質問が全部誘導だったと気づいた"}},
    {"subject": "取材の方法", "subject_type": "カテゴリ", "relation": "属する", "object": "仕事の流儀", "object_type": "領域"},
    {"subject": "駒木乃英人", "subject_type": "人物", "relation": "関心を持つ", "object": "仕事の流儀", "object_type": "領域"}
  ]
}
```

- Keep the opinion text itself out of the graph and in the Vector RAG body. The graph holds only what it is about (the node) and his stance (`駒木乃の評価`)
- Write what he does and what he avoids the same way; the difference is in the value

**Reached by this question**: 「取材の方法で気をつけていることは？」 → seed 取材の方法 → 質問を三つに絞る, 誘導質問 (each with his view)

### A-8. Places (add facts that are certainly true)

> **Source**: "The blackboard at the camp school" in Sample03_Impressions (Zaatari, Jordan): three languages on one blackboard. / "Nour's notebook": the box for her dream for the future was left blank.

```json
{
  "triples": [
    {"subject": "ザアタリ難民キャンプ", "subject_type": "場所", "relation": "所在する", "object": "ヨルダン", "object_type": "場所"},
    {"subject": "ザアタリ難民キャンプ", "subject_type": "場所", "relation": "分類される", "object": "移民・難民", "object_type": "カテゴリ", "props": {"駒木乃の関わり": "現地取材（2024年1〜2月）"}},
    {"subject": "移民・難民", "subject_type": "カテゴリ", "relation": "属する", "object": "取材テーマ", "object_type": "領域"},
    {"subject": "ヌール・ハッダード", "subject_type": "人物", "relation": "暮らす", "object": "ザアタリ難民キャンプ", "object_type": "場所", "props": {"立場": "キャンプ内の学校の生徒"}}
  ],
  "node_props": [
    {"entity": "ザアタリ難民キャンプ", "key": "学校の様子", "value": "三つの言語が同じ黒板に並ぶ"}
  ]
}
```

- One certain general fact, such as "the Zaatari camp is in Jordan", lets a question about "Jordan" reach it (4.4)
- About people, write only what the source says (that Nour is a pupil is in the source)

**Reached by this question**: 「ヨルダンで取材したことは？」 → seed ヨルダン → ザアタリ難民キャンプ, 移民・難民, ヌール・ハッダード

### A-9. Information that changes over time (the newer row wins)

> **Source**: "Joining Hinode Systems" (2013/4/1) and "Going freelance" (2019/4/15) in Sample02_Experience: he spent three days on what to put on his business card and printed "journalist".

Row 1 (`create_date`: 2013/4/1)

```json
{
  "node_props": [
    {"entity": "駒木乃英人", "key": "肩書き", "value": "システム開発会社の社員"}
  ]
}
```

Row 2 (`create_date`: 2019/4/15)

```json
{
  "triples": [
    {"subject": "駒木乃英人", "subject_type": "人物", "relation": "経験する", "object": "独立", "object_type": "出来事", "props": {"時期": "2019年4月"}}
  ],
  "node_props": [
    {"entity": "駒木乃英人", "key": "肩書き", "value": "フリージャーナリスト"}
  ]
}
```

- When several rows set the same key (`肩書き`, title) on the same node, the value from the row with the newest `create_date` (the Notion timestamp column) stays; older values leave the graph
- If the old value is also asked about, keep it as an edge with a period (A-3) rather than a property. The text stays on the Vector side for the story
- Without `create_date`, every row gets the ingestion date and there is no telling which is newer (section 8)

**Reached by this question**: 「駒木乃さんの肩書きは？」 → seed 駒木乃英人 → "肩書き = フリージャーナリスト" (the 2013 value is gone), 独立

### A-10. What he turned down or gave up (write what happened)

> **Source**: "The job I turned down" (2024/8/14) in Sample02_Experience: he refused a commission whose conclusion an advertiser had fixed in advance; it was worth a third of his yearly income. / "A commission with the conclusion first" in Sample10_Articles (Frontline Review).

```json
{
  "triples": [
    {"subject": "駒木乃英人", "subject_type": "人物", "relation": "断る", "object": "結論が先にある記事の依頼", "object_type": "出来事", "props": {"時期": "2024年8月", "理由": "広告主の意向で結論が決まっていた", "規模": "年間収入の三分の一に相当"}},
    {"subject": "結論が先にある依頼", "subject_type": "作品", "relation": "題材とする", "object": "結論が先にある記事の依頼", "object_type": "出来事"},
    {"subject": "結論が先にある依頼", "subject_type": "作品", "relation": "掲載される", "object": "Frontline Review", "object_type": "媒体", "props": {"掲載日": "2024年9月3日"}}
  ]
}
```

- Do not create a "does not ..." relation, which would connect to something that does not exist. Use what happened (`断る`, turned down) as the predicate and make what he turned down an event node; reasons and size go into `props`
- Connecting the article he wrote about it lets the article lead to the story too (give the article and the event different names so they stay two nodes)
- Only the first three `props` of an edge reach the prompt; write the important ones first

**Reached by this question**: 「結論が先にある依頼を断ったのはなぜ？」 → seed 結論が先にある依頼 → 結論が先にある記事の依頼 (with reason and size), 駒木乃英人, Frontline Review

### A-11. Rows about someone else (a shop or an organisation)

> **Source**: "The back door of Bar Cielo" in Sample02_Experience: his stepfather's bar was called Cielo, Spanish for "sky", though the stepfather said he chose it for the sound. / "The listener at the counter": helping with Sunday prep, he heard the early customers' grumbles. / "My stepfather collapses": Cielo closed for a month.

```json
{
  "triples": [
    {"subject": "駒木乃真吾", "subject_type": "人物", "relation": "経営する", "object": "バー Cielo", "object_type": "組織"},
    {"subject": "バー Cielo", "subject_type": "組織", "relation": "所在する", "object": "墨田", "object_type": "場所"},
    {"subject": "駒木乃英人", "subject_type": "人物", "relation": "手伝う", "object": "バー Cielo", "object_type": "組織", "props": {"内容": "日曜の仕込み。開店前の客の愚痴を聞いた"}}
  ],
  "node_props": [
    {"entity": "バー Cielo", "key": "名前の由来", "value": "スペイン語で「空」。継父は響きで決めた"},
    {"entity": "バー Cielo", "key": "休業", "value": "2025年6月、継父が倒れて一ヶ月閉めた"}
  ]
}
```

- Even when it is not about the protagonist, something that matters to him (the family bar, an organisation he covered) is written with that node as the subject
- Shops and organisations take `node_props` too; information that only concerns them, such as the name's origin or a closure, goes there

**Reached by this question**: 「シエロの名前の由来は？」 → seed バー Cielo（別名「シエロ」から） → "名前の由来" (name origin) as a property, 駒木乃真吾, 墨田

### A-12. Aliases and spelling variants (resolve them in dictionary.json)

> **Source**: "Starting a blog as Eight" in Sample02_Experience / Sample04_Tweets: "The name is Eight. My grandfather was a tango dancer, and it comes from the ocho, the figure-of-eight step."

```json
{
  "triples": [
    {"subject": "駒木乃英人", "subject_type": "人物", "relation": "開設する", "object": "南半球の風向き", "object_type": "媒体", "props": {"時期": "2014年11月"}}
  ],
  "node_props": [
    {"entity": "駒木乃英人", "key": "ペンネーム", "value": "Eight（祖父に教わったタンゴのステップ「オチョ」から）"}
  ]
}
```

- `dictionary.json` has `"南半球の風向き": "ブログ「南半球の風向き」"`, so the short name in the graph column still becomes the node with the full name, and a question using the short name seeds the same node
- A `呼ばれる` (is called) edge for the pen name would be a self-loop, because `Eight` is an alias of the protagonist, and would be dropped (section 5). Write it in `node_props`

**Reached by this question**: 「南半球の風向きはいつ始めた？」 → seed ブログ「南半球の風向き」（略称から） → 駒木乃英人 (with when he started it)

### A-13. One line for pasting into Notion

A-11 in the form you paste straight into Notion's graph column.

```text
{"triples":[{"subject":"駒木乃真吾","subject_type":"人物","relation":"経営する","object":"バー\u0020Cielo","object_type":"組織"},{"subject":"バー\u0020Cielo","subject_type":"組織","relation":"所在する","object":"墨田","object_type":"場所"},{"subject":"駒木乃英人","subject_type":"人物","relation":"手伝う","object":"バー\u0020Cielo","object_type":"組織","props":{"内容":"日曜の仕込み。開店前の客の愚痴を聞いた"}}],"node_props":[{"entity":"バー\u0020Cielo","key":"名前の由来","value":"スペイン語で「空」。継父は響きで決めた"},{"entity":"バー\u0020Cielo","key":"休業","value":"2025年6月、継父が倒れて一ヶ月閉めた"}]}
```

- No spaces between JSON tokens; one line
- A half-width space inside a value (such as `バー Cielo`) is written `\u0020`, so the paste cannot turn it into a line break, break the JSON and send the row to LLM extraction (section 2). It is read back as a normal space
- Sort the table by ID before pasting (section 7)
