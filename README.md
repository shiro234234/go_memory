変化図記録（Kivy版）— APK の作り方
ファイル
`main.py` … 画面（Kivy）
`go_core.py` … 棋譜の処理（Tkinter版と同じコード）
`buildozer.spec` … APK の設定
`.github/workflows/build-apk.yml` … GitHub 上で APK を自動で作る設定
（任意）`jp.ttf` … 日本語フォント。置くとそれを使います
日本語フォントについて
Kivy の標準フォントは日本語が出ません。次の順で探します。
このフォルダの `jp.ttf` / `jp.otf`（あれば最優先）
Android 内蔵の日本語フォント（`/system/fonts/NotoSansCJK-Regular.ttc` など）
多くの端末では 2 で表示されますが、文字が □ になる場合は、
Noto Sans JP などの無料フォントを `jp.ttf` という名前で `main.py` と同じ場所に置いて、作り直してください。
方法A: GitHub で作る（Linux のパソコンが無くてもよい）
GitHub でアカウントを作り、新しいリポジトリを作る（非公開でも可）。
このフォルダの中身をすべてアップロードする（`.github/workflows/build-apk.yml` も同じ場所に）。
リポジトリの「Actions」タブ → 「Build APK」 → 「Run workflow」。
15〜30分ほど待ち、終わったら画面下の「Artifacts」から `henkazu-apk` をダウンロード。
zip を展開して出てくる `.apk` をスマホに入れ、タップしてインストール
（「提供元不明のアプリ」を許可する必要があります）。
方法B: Linux / WSL で自分で作る
```
pip install buildozer
buildozer android debug
```
`bin/` の中に `.apk` ができます。
パソコンで画面だけ試す
```
pip install kivy
python main.py
```
注意
保存データはアプリ専用の場所に、路数ごとに `go_data_9.json` などで保存されます。
Pydroid 3 で使っていた保存ファイルは自動では引き継がれません。
作るのは試用向けの debug 版です（Google Play 公開用ではありません）。
ビルド環境（2026年12月に更新）
Google Play の要件（API 36 向け・16KB ページ対応）に合わせ、python-for-android `v2026.05.09`、NDK 28c、`android.api = 36`、buildozer 1.6.0 を使います。
動作確認済みの旧環境（API 33・Kivy 2.3.0）の一式は `go_kifu_kivy_v1.0.4_stable.zip` に残してあります。
新しい環境で失敗したときは、「Show the end of the log」の出力か `build.log` を見て原因を探します。
エラーで落ちたとき（v1.0.6 から）
入口は `main.py`、アプリ本体は `go_app.py` です。
起動中にエラーで落ちると、原因を記録して画面に表示します。「コピー」で文面をコピーできます。
強制終了（メモリ違反など）の場合は、次の起動で記録を表示します。「閉じる（記録を消す）」を押すと、次の起動から通常どおり始まります。
