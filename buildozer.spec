[app]
title = 変化図記録
package.name = henkazu
package.domain = org.gokifu
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,ttf,otf,ttc
version = 1.0.0
requirements = python3,kivy==2.3.0
orientation = all
fullscreen = 0

# Android
android.archs = arm64-v8a, armeabi-v7a
android.api = 33
android.minapi = 24
android.ndk = 25b
android.accept_sdk_license = True
android.allow_backup = True

# python-for-android を、Kivy 2.3.0（Python 3.11）で動く版に固定する（最新版は Python 3.14 になり合わない）
p4a.branch = v2024.01.21

[buildozer]
log_level = 2
warn_on_root = 1
