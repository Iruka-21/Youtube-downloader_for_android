import os
import re
import threading
import time
from kivy.app import App
from kivy.clock import Clock
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.dropdown import DropDown
import yt_dlp

# 保存先フォルダ（Android標準のDownloadフォルダ）
DOWNLOAD_DIR = "/sdcard/Download"

KV = """
<MainLayout>:
    orientation: 'vertical'
    padding: dp(14)
    spacing: dp(8)
    canvas.before:
        Color:
            rgba: 0.1, 0.12, 0.15, 1
        Rectangle:
            pos: self.pos
            size: self.size

    # タイトルバー
    Label:
        text: "YouTube Downloader Pro"
        font_size: '20sp'
        bold: True
        size_hint_y: None
        height: dp(32)
        color: 0.3, 0.65, 1, 1

    # 複数行URL入力エリア
    TextInput:
        id: url_input
        hint_text: "URLを入力 (1行に1つ / プレイリスト対応)"
        multiline: True
        size_hint_y: None
        height: dp(85)
        background_color: 0.16, 0.19, 0.24, 1
        foreground_color: 1, 1, 1, 1
        cursor_color: 0.3, 0.65, 1, 1
        font_size: '12sp'
        padding: [dp(8), dp(8)]

    # 設定パネル (画質・サムネイル・字幕)
    BoxLayout:
        size_hint_y: None
        height: dp(38)
        spacing: dp(8)

        Button:
            id: quality_btn
            text: "画質: 最高画質"
            font_size: '12sp'
            background_color: 0.22, 0.26, 0.33, 1
            on_release: root.open_quality_dropdown(self)

        ToggleButton:
            id: thumb_btn
            text: "画像埋込: ON"
            state: 'down'
            font_size: '12sp'
            background_color: (0.15, 0.6, 0.3, 1) if self.state == 'down' else (0.3, 0.3, 0.3, 1)
            on_release: root.toggle_btn_text(self, "画像埋込")

        ToggleButton:
            id: sub_btn
            text: "字幕: OFF"
            font_size: '12sp'
            background_color: (0.15, 0.6, 0.3, 1) if self.state == 'down' else (0.3, 0.3, 0.3, 1)
            on_release: root.toggle_btn_text(self, "字幕")

    # アクションボタン（開始 / 中断）
    BoxLayout:
        size_hint_y: None
        height: dp(44)
        spacing: dp(10)

        Button:
            id: start_btn
            text: "ダウンロード開始"
            font_size: '15sp'
            bold: True
            background_color: 0.12, 0.65, 0.35, 1
            on_release: root.start_download()

        Button:
            id: cancel_btn
            text: "中断"
            font_size: '14sp'
            disabled: True
            size_hint_x: 0.3
            background_color: 0.8, 0.2, 0.2, 1
            on_release: root.request_cancel()

    # W（ダブル）進捗表示エリア
    BoxLayout:
        orientation: 'vertical'
        size_hint_y: None
        height: dp(68)
        spacing: dp(3)

        Label:
            id: overall_label
            text: "全体進捗: 待機中"
            font_size: '11sp'
            bold: True
            halign: 'left'
            text_size: self.size
            color: 0.9, 0.9, 0.9, 1

        ProgressBar:
            id: overall_bar
            max: 100
            value: 0
            size_hint_y: None
            height: dp(8)

        Label:
            id: current_label
            text: "現在のプロセス: 待機中"
            font_size: '11sp'
            halign: 'left'
            text_size: self.size
            color: 0.35, 0.7, 1, 1

        ProgressBar:
            id: current_bar
            max: 100
            value: 0
            size_hint_y: None
            height: dp(8)

    # リアルタイムログコンソール
    TextInput:
        id: log_box
        text: "【処理プロセス ログ】\\n"
        readonly: True
        background_color: 0.06, 0.08, 0.1, 1
        foreground_color: 0.75, 0.85, 0.95, 1
        font_size: '10sp'
"""


class MainLayout(BoxLayout):
    selected_quality = "best"
    is_downloading = False
    cancel_requested = False

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.init_dropdown()

    def init_dropdown(self):
        """画質選択ドロップダウンの初期化"""
        self.dropdown = DropDown()
        options = [
            ("最高画質 (自動)", "best"),
            ("1080p (Full HD)", "1080"),
            ("720p (HD)", "720"),
            ("480p (SD)", "480"),
            ("音声のみ (MP3)", "mp3"),
        ]
        for text, val in options:
            btn = Button(
                text=text,
                size_hint_y=None,
                height=dp(40),
                background_color=(0.18, 0.22, 0.28, 1),
            )
            btn.bind(
                on_release=lambda b, v=val, t=text: self.set_quality(v, t)
            )
            self.dropdown.add_widget(btn)

    def open_quality_dropdown(self, widget):
        self.dropdown.open(widget)

    def set_quality(self, val, text):
        self.selected_quality = val
        self.ids.quality_btn.text = f"画質: {text.split()[0]}"
        self.dropdown.dismiss()

    def toggle_btn_text(self, widget, label):
        status = "ON" if widget.state == "down" else "OFF"
        widget.text = f"{label}: {status}"
        widget.background_color = (
            (0.15, 0.6, 0.3, 1)
            if widget.state == "down"
            else (0.25, 0.28, 0.35, 1)
        )

    def log(self, msg):
        Clock.schedule_once(
            lambda dt: setattr(
                self.ids.log_box,
                "text",
                self.ids.log_box.text
                + f"[{time.strftime('%H:%M:%S')}] {msg}\n",
            )
        )

    def set_ui_text(self, widget_id, text):
        Clock.schedule_once(
            lambda dt: setattr(getattr(self.ids, widget_id), "text", text)
        )

    def set_ui_bar(self, widget_id, val):
        Clock.schedule_once(
            lambda dt: setattr(getattr(self.ids, widget_id), "value", val)
        )

    def request_cancel(self):
        if self.is_downloading:
            self.cancel_requested = True
            self.log("⚠️ ダウンロード中断を要求しました...")
            self.ids.cancel_btn.disabled = True

    def start_download(self):
        urls = [
            u.strip()
            for u in self.ids.url_input.text.splitlines()
            if u.strip()
        ]
        if not urls:
            self.log("⚠️ URLが入力されていません。")
            return

        self.is_downloading = True
        self.cancel_requested = False
        self.ids.start_btn.disabled = True
        self.ids.cancel_btn.disabled = False
        self.set_ui_bar("overall_bar", 0)
        self.set_ui_bar("current_bar", 0)

        threading.Thread(
            target=self._run_batch, args=(urls,), daemon=True
        ).start()

    def progress_hook(self, d):
        if self.cancel_requested:
            raise Exception("ユーザーによる中断")

        status = d.get("status")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate", 0)
            downloaded = d.get("downloaded_bytes", 0)
            speed = d.get("speed", 0)
            eta = d.get("eta", 0)

            speed_str = (
                f"{speed / (1024*1024):.1f}MB/s" if speed else "-- MB/s"
            )
            eta_str = f"残{eta}秒" if eta else ""

            vcodec = d.get("info_dict", {}).get("vcodec", "none")
            kind = "音声" if vcodec == "none" else "映像"

            if total > 0:
                percent = (downloaded / total) * 100
                self.set_ui_bar("current_bar", percent)
                self.set_ui_text(
                    "current_label",
                    f"[{kind}受信中] {percent:.1f}% ({speed_str} | {eta_str})",
                )
        elif status == "finished":
            self.set_ui_bar("current_bar", 100)
            self.set_ui_text(
                "current_label", "[処理中] 動画・音声の結合・変換処理中..."
            )

    def postprocessor_hook(self, d):
        status = d.get("status")
        pp = d.get("postprocessor", "")
        if status == "started":
            if "ExtractAudio" in pp:
                self.log("⚙️ MP3音声変換を開始...")
            elif "Merger" in pp:
                self.log("⚙️ 映像と音声を結合中...")
            elif "EmbedThumbnail" in pp:
                self.log("🖼️ サムネイル画像を埋め込み中...")

    def _run_batch(self, urls):
        total = len(urls)
        success = 0
        self.log(f"🚀 一括ダウンロード開始 (全 {total} 件)")

        # オプション組み立て
        embed_thumb = self.ids.thumb_btn.state == "down"
        get_subtitles = self.ids.sub_btn.state == "down"
        quality = self.selected_quality

        postprocessors = []
        if quality == "mp3":
            format_opts = {"format": "bestaudio/best"}
            postprocessors.append(
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            )
        else:
            limit = {"1080": 1080, "720": 720, "480": 480}.get(quality)
            f_str = (
                f"bestvideo[height<={limit}]+bestaudio/best[height<={limit}]"
                if limit
                else "bestvideo+bestaudio/best"
            )
            format_opts = {"format": f_str, "merge_output_format": "mp4"}

        if embed_thumb:
            postprocessors.append({"key": "EmbedThumbnail"})
            if quality != "mp3":
                postprocessors.append({"key": "FFmpegMetadata"})

        # プレイリスト連番＆サブフォルダ自動整理
        outtmpl = os.path.join(
            DOWNLOAD_DIR,
            "%(playlist_title&{}/|)s%(playlist_index&{:02d}_|)s%(title)s.%(ext)s".format(
                "%(playlist_title)s", "%(playlist_index)d"
            ),
        )

        ydl_opts = {
            "outtmpl": outtmpl,
            "progress_hooks": [self.progress_hook],
            "postprocessor_hooks": [self.postprocessor_hook],
            "postprocessors": postprocessors,
            "writethumbnail": embed_thumb,
            "windowsfilenames": True,  # 安全なファイル名（文字化け防止）
            "restrictfilenames": False,
            "ignoreerrors": True,
            "extractor_args": {
                "youtube": {"player_client": ["tv", "web_safari", "android"]}
            },
            "socket_timeout": 30,
            "retries": 10,
            **format_opts,
        }

        if get_subtitles:
            ydl_opts["writesubtitles"] = True
            ydl_opts["subtitleslangs"] = ["ja", "en"]
            ydl_opts["subtitlesformat"] = "srt"

        for i, url in enumerate(urls, start=1):
            if self.cancel_requested:
                self.log("🛑 ダウンロードを中断しました。")
                break

            self.set_ui_bar("overall_bar", ((i - 1) / total) * 100)
            self.set_ui_text(
                "overall_label", f"全体進捗: [{i}/{total}] 件目を処理中..."
            )
            self.set_ui_text(
                "current_label", "[解析中] 動画情報を取得しています..."
            )
            self.set_ui_bar("current_bar", 0)

            self.log(f"▶ [{i}/{total}] 解析中: {url}")

            try:
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    ydl.download([url])
                success += 1
                self.log(f"✔ [{i}/{total}] 保存完了！")
            except Exception as e:
                if self.cancel_requested:
                    break
                self.log(f"❌ エラー (スキップ): {str(e)[:40]}")

        self.set_ui_bar("overall_bar", 100 if not self.cancel_requested else 0)
        self.set_ui_bar("current_bar", 0)
        self.set_ui_text(
            "overall_label", f"一括処理完了 ({success}/{total} 件 成功)"
        )
        self.set_ui_text("current_label", "現在のプロセス: 待機中")

        Clock.schedule_once(
            lambda dt: setattr(self.ids.start_btn, "disabled", False)
        )
        Clock.schedule_once(
            lambda dt: setattr(self.ids.cancel_btn, "disabled", True)
        )
        self.is_downloading = False
        self.cancel_requested = False


class YTDownloaderApp(App):

    def build(self):
        Builder.load_string(KV)
        return MainLayout()


if __name__ == "__main__":
    YTDownloaderApp().run()
