[app]
title = 自分専用囲碁記録
icon.filename = %(source.dir)s/icon.png
package.name = igokiroku
package.domain = org.go
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,ttf,otf,ttc
version = 1.0.11
# Python 3.13 以降だと、requests の依存(charset_normalizer)が Android 用の既製ホイールに解決されて入れられないため、3.12 に固定する
requirements = python3==3.12.12,hostpython3==3.12.12,kivy
orientation = all
fullscreen = 0

# Android（Google Play の要件: API 36 向け、64bit、16KBページ対応の NDK）
# 32bit(armeabi-v7a) は Python 3.12 の部品のビルドで失敗するため外す（Google Play は64bitが必須で、32bitは任意）
android.archs = arm64-v8a
android.api = 36
# Python 3.12 の部品(grp)が使う関数が Android 8.0 (API 26) 以降でないと宣言されないため、最小を26にする
android.minapi = 26
android.ndk = 28c
android.accept_sdk_license = True
android.allow_backup = True
# Google Play に出すときは AAB 形式（buildozer android release で作る）
android.release_artifact = aab
# 戻るボタン／戻るジェスチャーを、これまでどおりアプリ側で受け取る
android.extra_manifest_application_arguments = ./extra_manifest_application_arguments.xml

# python-for-android（2026年5月版。Kivy 2.3.1 / Gradle 8.14 / NDK 28c が既定。Python は上で 3.12 に固定）
p4a.branch = v2026.05.09

[buildozer]
log_level = 2
warn_on_root = 1
