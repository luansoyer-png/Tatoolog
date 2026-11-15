[app]
title = Studio Manager
package.name = studiomanager
package.domain = com.studiomanager
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json,toml
version = 1.0.0
requirements = python3,flet,httpx,certifi,opencv-python-headless,pillow
android.permissions = INTERNET,ACCESS_NETWORK_STATE,CAMERA,READ_MEDIA_IMAGES,WRITE_EXTERNAL_STORAGE
android.uses_cleartext_traffic = true
orientation = portrait
fullscreen = 0
android.api = 34
android.minapi = 24
android.ndk = 25b
android.archs = arm64-v8a,armeabi-v7a

