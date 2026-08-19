[app]
title = YTDownloader Pro
package.name = ytdownloaderpro
package.domain = org.myapp
source.dir = .
source.include_exts = py,png,jpg,kv,atlas
version = 1.1.0

# 必須ライブラリ (ffmpegのレシピを内包)
requirements = python3,kivy,yt-dlp,urllib3,certifi,ffmpeg

# Android 権限設定（Downloadフォルダへの直接アクセス）
android.permissions = INTERNET,WRITE_EXTERNAL_STORAGE,READ_EXTERNAL_STORAGE,MANAGE_EXTERNAL_STORAGE
android.api = 33
android.minapi = 24
android.archs = arm64-v8a

# 画面向き（縦画面固定）
orientation = portrait

[buildozer]
log_level = 2
warn_on_root = 1
