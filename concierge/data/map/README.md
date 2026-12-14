# 答えの地図の背景と目印の出典(2026-12-07)

答えの地図(`concierge/map.py`・`python -X utf8 -m concierge map`。説明は `docs/answer-map.md`)が読むデータの記録です。

## 陸地の形 `land.json`

| 項目 | 値 |
|---|---|
| 元のデータ | Natural Earth 1:10m Physical Vectors「Land」(`ne_10m_land`) |
| 取得元 | Natural Earth の公式のリポジトリの GeoJSON `https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_land.geojson` |
| 取得した日 | 2026-12-07(1 回だけ。HTTP 200・10,157,965 バイト) |
| 取得したファイルの sha256 | `1ac90796408bc6ad6911d69448485d3c4dbf2190370080368a09976e1c9f7416`(`land.json` の `source.sha256` にも入れた) |
| 版 | リポジトリの `master` の枝の、取得した日の時点のもの。版の番号は確かめていない(ファイルの中に版の記録が無い) |
| 利用条件 | パブリックドメイン(https://www.naturalearthdata.com/about/terms-of-use/)。図の下に「海岸線: Natural Earth」と入れる |

作り方(`tools/build_map_land.py`。Python の標準ライブラリだけ。答える側からは呼ばない):

1. 経度 136.0〜142.8・緯度 32.8〜38.2(既定の出発地の東京駅から直線 250 km が入る範囲。横浜からの 250 km も入る)で切り出す(Sutherland–Hodgman)。
2. 陸地の外側の輪だけを使う(穴の輪 = 湖などは捨てる)。**県境・湖は描かない。**
3. 線を間引く(Douglas–Peucker。図の上で 0.5 ピクセルほどの粗さ。経度 1 度 = 170 ピクセルの見本の計算で測る)。
4. 結果: 輪 19・点 816・14,152 バイト。

作り直すとき(リポジトリの直下で):

```
python -X utf8 tools/build_map_land.py --src <手元の ne_10m_land.geojson> --fetched-on <取得した日>
python -X utf8 tools/build_map_land.py --fetch          # 取得元から 1 回取得して作る(通信する)
```

## 目印

座標の出典を書けるものだけを置く(`concierge/map.py` の `LANDMARKS`)。

| 目印 | 緯度・経度 | 出典 |
|---|---|---|
| 東京 | 35.681, 139.767 | ホシビヨリ `generate_report.py` の `MAP_REF_POINTS`(main `a198cdd`) |
| 名古屋 | 35.170, 136.906 | 同上(既定の枠の外。枠を広げたときだけ見える) |
| 新潟 | 37.902, 139.023 | 同上(既定の枠の外) |
| 富士山(印) | 35.3606, 138.7274 | ヤマビヨリ `mountain_weather_core.py` の `MOUNTAINS` の `m012` 富士山(剣ヶ峰)(main `86c1777`。棚の `mountains.json` と同じ値) |

甲府・長野・静岡・前橋は、出典を書ける座標が手元に無いため置いていない(2026-12-07 の報告の「決めてほしいこと」)。

## 都市の点 `cities.json`(動かせる地図。2026-12-07 夜 第8部)

| 項目 | 値 |
|---|---|
| 元のデータ | Natural Earth 1:10m Cultural Vectors「Populated Places」(`ne_10m_populated_places`) |
| 取得元 | `https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_populated_places.geojson` |
| 取得した日 | 2026-12-07(1 回だけ。HTTP 200・19,359,003 バイト) |
| 取得したファイルの sha256 | `9b8e3de09048ef00dfc70357dbb9fa324493f214b5e0ae4daf1aa79a8d10116b`(`cities.json` の `source.sha256` にも入れた) |
| 利用条件 | パブリックドメイン(https://www.naturalearthdata.com/about/terms-of-use/)。図の下に「海岸線と都市: Natural Earth」と入れる |

作り方(`tools/build_map_cities.py`。Python の標準ライブラリだけ。答える側からは呼ばない): 陸地の形と同じ枠(経度 136.0〜142.8・緯度 32.8〜38.2)に入る、`ADM0_A3` が `JPN` で、`FEATURECLA` が首都・県庁所在地(`Admin-0 capital`・`Admin-1 capital`・`Admin-1 region capital`)の点だけ。名前は Natural Earth の日本語の名前 `name_ja`(無ければ置かない)。結果: 16 か所(新潟市・福島市・富山市・長野市・金沢市・宇都宮市・前橋市・水戸市・福井市・東京都・甲府市・横浜市・岐阜市・名古屋市・静岡市・津市)。**さいたま市・千葉市は、このファイルの首都・県庁所在地の印が無いため入っていない**(足していない)。地図では、マークと重なる都市・出発地のすぐ近くの都市は出さない。

```
python -X utf8 tools/build_map_cities.py --src <手元の ne_10m_populated_places.geojson> --fetched-on <取得した日>
python -X utf8 tools/build_map_cities.py --fetch          # 取得元から 1 回取得して作る(通信する)
```
