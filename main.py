import flet as ft
import sqlite3
import os
import shutil
import json
import random

# ==========================================
# 💾 1. 数据库底层
# ==========================================
DB_FILENAME = 'dj_sets.db'

def get_db_path():
    storage_path = os.environ.get("FLET_APP_STORAGE")
    if not storage_path: return DB_FILENAME 
    target_path = os.path.join(storage_path, DB_FILENAME)
    if not os.path.exists(target_path):
        try:
            source_path = os.path.join(os.getcwd(), DB_FILENAME)
            shutil.copy(source_path, target_path)
        except: return DB_FILENAME
    return target_path

DB_NAME = get_db_path()
SPOTIFY_GREEN = "#1DB954"
DARK_BG = "#121212"
CARD_BG = "#282828"

def db_query(sql, params=()):
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return rows

def db_exec(sql, params=()):
    conn = sqlite3.connect(DB_NAME)
    conn.execute(sql, params)
    conn.commit()
    conn.close()

# ==========================================
# 🧠 2. 核心业务逻辑
# ==========================================

ALL_SONG_NAMES = []

def load_all_song_names():
    global ALL_SONG_NAMES
    try:
        rows = db_query('SELECT name FROM songs_library ORDER BY name ASC')
        ALL_SONG_NAMES = [r['name'] for r in rows]
        print(f"Loaded {len(ALL_SONG_NAMES)} songs for autocomplete.")
    except:
        ALL_SONG_NAMES = []

def get_stats():
    try:
        c = db_query('SELECT COUNT(*) FROM songs_library')[0][0]
        s = db_query('SELECT COUNT(*) FROM dj_sets')[0][0]
        return c, s
    except: return 0, 0

def get_ai_recs(song_name):
    rows = db_query('SELECT * FROM songs_library WHERE name = ?', (song_name,))
    if not rows: return []
    curr = rows[0]
    cands = db_query('SELECT * FROM songs_library WHERE bpm BETWEEN ? AND ? AND name != ? LIMIT 50', 
                     (curr['bpm']-10, curr['bpm']+10, song_name))
    scored = []
    for r in cands:
        s = 100 - abs(r['bpm'] - curr['bpm']) * 2
        if r['style'] == curr['style']: s += 20
        if r['key'] == curr['key']: s += 30
        scored.append({'name': r['name'], 'bpm': r['bpm'], 'key': r['key'], 'info': f"{r['bpm']} BPM | {r['key']}", 'score': s})
    scored.sort(key=lambda x: x['score'], reverse=True)
    return scored[:6]

def save_new_set(name, style, songs_data):
    duration = len(songs_data) * 5
    db_exec('INSERT INTO dj_sets (name, duration, style, songs) VALUES (?, ?, ?, ?)',
            (name, duration, style, json.dumps(songs_data)))

def get_all_sets():
    try:
        rows = db_query('SELECT * FROM dj_sets ORDER BY created_at DESC')
        results = []
        for row in rows:
            d = dict(row)
            try: d['songs'] = json.loads(row['songs'])
            except: d['songs'] = []
            results.append(d)
        return results
    except Exception as e:
        return []

def delete_set(set_id):
    db_exec('DELETE FROM dj_sets WHERE id = ?', (set_id,))

# ==========================================
# 🧩 UI 组件
# ==========================================

# 辅助函数：显示消息提示 (修复 AttributeError)
def show_snack(page, message, color=ft.Colors.WHITE):
    page.snack_bar = ft.SnackBar(content=ft.Text(message, color=color))
    page.snack_bar.open = True
    page.update()

class AutoSuggestTextField(ft.Column):
    def __init__(self, initial_value="", hint_text="输入歌名...", height=40):
        super().__init__()
        self.spacing = 0
        self.expand = True
        
        self.text_field = ft.TextField(
            value=initial_value,
            hint_text=hint_text,
            text_size=14,
            height=height,
            border_width=0,
            bgcolor="transparent",
            on_change=self.handle_input_change,
            text_style=ft.TextStyle(color="white")
        )

        self.suggestions_list = ft.ListView(height=0, spacing=2, padding=5)
        
        self.suggestions_container = ft.Container(
            content=self.suggestions_list,
            bgcolor="#111111",
            border_radius=ft.border_radius.only(bottom_left=8, bottom_right=8),
            border=ft.border.all(1, "#444"),
            visible=False,
            padding=0
        )

        self.controls = [self.text_field, self.suggestions_container]

    @property
    def value(self):
        return self.text_field.value
    
    @value.setter
    def value(self, val):
        self.text_field.value = val
        self.text_field.update()

    def handle_input_change(self, e):
        val = e.control.value.lower()
        if not val:
            self.close_suggestions()
            return

        matches = [s for s in ALL_SONG_NAMES if val in s.lower()][:10]
        
        if not matches:
            self.close_suggestions()
        else:
            self.suggestions_list.controls = [
                ft.Container(
                    content=ft.Row([
                        ft.Icon(ft.Icons.MUSIC_NOTE, size=12, color=SPOTIFY_GREEN),
                        ft.Text(name, size=14, color="white", weight="bold")
                    ]),
                    padding=10,
                    bgcolor="#222",
                    border_radius=4,
                    on_click=lambda e, n=name: self.select_suggestion(n),
                    ink=True,
                ) for name in matches
            ]
            
            total_height = len(matches) * 45
            self.suggestions_list.height = min(total_height, 200)
            self.suggestions_container.visible = True
            self.update()

    def select_suggestion(self, name):
        self.text_field.value = name
        self.close_suggestions()
        self.update()

    def close_suggestions(self):
        self.suggestions_container.visible = False
        self.suggestions_list.height = 0
        self.update()

class SongRowItem(ft.Container):
    def __init__(self, initial_value="", on_remove=None, on_ai_click=None):
        super().__init__()
        self.on_remove = on_remove
        self.on_ai_click = on_ai_click
        self.bgcolor = CARD_BG
        self.padding = 10
        self.border_radius = 8
        self.border = ft.border.all(1, "#333")
        self.margin = ft.margin.only(bottom=10)
        
        self.song_input = AutoSuggestTextField(initial_value=initial_value)
        
        self.txt_mix = ft.TextField(hint_text="手法 (Mix)", expand=True, text_size=12, height=35, content_padding=5, bgcolor="#222", border_radius=4)
        self.txt_cue = ft.TextField(hint_text="C点 (Cue)", expand=True, text_size=12, height=35, content_padding=5, bgcolor="#222", border_radius=4)
        
        self.content = ft.Column([
            ft.Row([
                ft.Icon(ft.Icons.MUSIC_NOTE, color=SPOTIFY_GREEN, size=16),
                self.song_input, 
                ft.IconButton(ft.Icons.SMART_TOY, icon_color=SPOTIFY_GREEN, tooltip="AI", on_click=self.handle_ai),
                ft.IconButton(ft.Icons.CLOSE, icon_color="red", icon_size=18, on_click=self.handle_remove),
            ], alignment="spaceBetween", vertical_alignment=ft.CrossAxisAlignment.START),
            ft.Row([self.txt_mix, self.txt_cue])
        ], spacing=5)

    @property
    def song_value(self):
        return self.song_input.value

    def handle_remove(self, e):
        if self.on_remove: self.on_remove(self)

    def handle_ai(self, e):
        if self.on_ai_click: self.on_ai_click(self)

# ==========================================
# 🚀 主程序入口
# ==========================================
def main(page: ft.Page):
    load_all_song_names()

    page.title = "DJ Set Studio"
    page.theme_mode = ft.ThemeMode.DARK
    page.padding = 0
    page.bgcolor = DARK_BG
    page.window_width = 390
    page.window_height = 844

    def switch_tab(e):
        index = e.control.selected_index
        routes = ["/", "/create", "/mysets", "/library"]
        if 0 <= index < len(routes):
            page.go(routes[index])

    nav_bar = ft.NavigationBar(
        bgcolor="black",
        selected_index=0,
        on_change=switch_tab,
        destinations=[
            ft.NavigationBarDestination(icon=ft.Icons.DASHBOARD, label="主页"),
            ft.NavigationBarDestination(icon=ft.Icons.ADD_CIRCLE, label="创作"),
            ft.NavigationBarDestination(icon=ft.Icons.QUEUE_MUSIC, label="作品"),
            ft.NavigationBarDestination(icon=ft.Icons.LIBRARY_MUSIC, label="曲库"),
        ]
    )

    # 1. Dashboard
    def build_dashboard():
        s_count, dj_count = get_stats()
        insp = db_query('SELECT * FROM songs_library ORDER BY RANDOM() LIMIT 1')
        insp_data = insp[0] if insp else None

        def start_with_insp(e):
            page.session.set("init_song", insp_data['name'])
            nav_bar.selected_index = 1
            nav_bar.update()
            page.go("/create")

        return ft.Container(
            padding=20,
            content=ft.Column([
                ft.Text("DJ Studio", size=28, weight="bold", color=SPOTIFY_GREEN),
                ft.Divider(height=20, color="transparent"),
                ft.Row([
                    ft.Container(
                        content=ft.Column([
                            ft.Text("总曲库", color="grey", size=12),
                            ft.Text(str(s_count), size=24, weight="bold")
                        ]),
                        bgcolor=CARD_BG, padding=15, border_radius=10, expand=True,
                        on_click=lambda _: (setattr(nav_bar, 'selected_index', 3), page.go("/library"))
                    ),
                    ft.Container(
                        content=ft.Column([
                            ft.Text("我的作品", color="grey", size=12),
                            ft.Text(str(dj_count), size=24, weight="bold", color=SPOTIFY_GREEN)
                        ]),
                        bgcolor=CARD_BG, padding=15, border_radius=10, expand=True,
                        on_click=lambda _: (setattr(nav_bar, 'selected_index', 2), page.go("/mysets"))
                    )
                ]),
                ft.Divider(height=20, color="transparent"),
                ft.Container(
                    content=ft.Column([
                        ft.Text("💡 今日灵感", weight="bold"),
                        ft.Text(insp_data['name'] if insp_data else "暂无数据", size=16, weight="w500"),
                        ft.Text(f"{insp_data['bpm']} BPM  •  {insp_data['key']}" if insp_data else "", color="grey", size=12),
                        ft.Container(height=10),
                        ft.ElevatedButton("用它开局", color="white", bgcolor=SPOTIFY_GREEN, 
                                          on_click=start_with_insp if insp_data else None)
                    ]),
                    bgcolor=CARD_BG, padding=20, border_radius=10, width=400
                )
            ])
        )

    # 2. Create
    def build_create():
        name_tf = ft.TextField(label="Set 名称", border_color="#333", height=45, text_size=14)
        style_dd = ft.Dropdown(label="风格", options=[ft.dropdown.Option(x) for x in ["Mixed", "House", "Techno", "Pop"]], text_size=14)
        
        songs_list_view = ft.ListView(expand=True, spacing=0, padding=ft.padding.only(bottom=100))
        
        bs = ft.BottomSheet(content=ft.Container()) 
        page.overlay.append(bs)
        
        active_row = None 

        def remove_row(row):
            songs_list_view.controls.remove(row)
            page.update()

        def open_ai(row):
            nonlocal active_row
            active_row = row
            q = row.song_value
            if not q:
                # 修复：使用 show_snack 辅助函数
                show_snack(page, "请先输入歌名", color=ft.Colors.RED)
                return
            
            recs = get_ai_recs(q)
            items = []
            if not recs: items.append(ft.Text("无推荐结果", text_align="center", color="grey"))
            
            for r in recs:
                items.append(
                    ft.ListTile(
                        leading=ft.Icon(ft.Icons.AUTO_AWESOME, color=SPOTIFY_GREEN),
                        title=ft.Text(r['name']),
                        subtitle=ft.Text(r['info']),
                        on_click=lambda e, name=r['name']: apply_ai(name)
                    )
                )
            
            bs.content = ft.Container(
                ft.ListView(items, height=250), 
                padding=20, bgcolor=CARD_BG, border_radius=ft.border_radius.vertical(top=15)
            )
            bs.open = True
            page.update()

        def apply_ai(name):
            bs.open = False
            add_row(name)
            page.update()

        def add_row(val=""):
            row = SongRowItem(initial_value=val, on_remove=remove_row, on_ai_click=open_ai)
            songs_list_view.controls.append(row)

        def save_action(e):
            if not name_tf.value:
                # 修复：使用 show_snack
                show_snack(page, "请输入 Set 名称!", color=ft.Colors.YELLOW)
                return
            
            data = []
            for ctrl in songs_list_view.controls:
                if isinstance(ctrl, SongRowItem) and ctrl.song_value:
                    data.append({
                        "name": ctrl.song_value,
                        "technique": ctrl.txt_mix.value,
                        "cue_out": ctrl.txt_cue.value,
                        "bpm": "?", "key": "?", "energy": 0, "style": "Mixed"
                    })
            
            if data:
                save_new_set(name_tf.value, style_dd.value or "Mixed", data)
                # 修复：使用 show_snack
                show_snack(page, "✅ 保存成功", color=SPOTIFY_GREEN)
                nav_bar.selected_index = 2
                page.go("/mysets")

        init_val = page.session.get("init_song")
        if init_val:
            add_row(init_val)
            page.session.remove("init_song")
        else:
            add_row()

        return ft.Container(
            padding=20, 
            expand=True,
            content=ft.Column([
                ft.Text("创建新 Set", size=24, weight="bold"),
                name_tf,
                style_dd,
                ft.Divider(color="transparent", height=10),
                ft.Text("歌曲列表", color="grey"),
                ft.Container(songs_list_view, expand=True), 
                ft.Row([
                    ft.ElevatedButton("添加", icon=ft.Icons.ADD, bgcolor="#333", color="white", expand=True, on_click=lambda e: (add_row(), page.update())),
                    ft.ElevatedButton("保存", icon=ft.Icons.SAVE, bgcolor=SPOTIFY_GREEN, color="white", expand=True, on_click=save_action),
                ])
            ], expand=True)
        )

    # 3. My Sets
    def build_mysets():
        sets = get_all_sets()
        lv = ft.ListView(expand=True, spacing=20, padding=20)
        
        if not sets:
            lv.controls.append(ft.Container(content=ft.Text("还没有作品", color="grey"), alignment=ft.alignment.center, margin=50))

        def delete_handler(sid):
            delete_set(sid)
            page.go("/library") # 强制刷新
            page.go("/mysets")

        for s in sets:
            track_items = []
            for i, song in enumerate(s['songs']):
                meta = f"{song.get('technique','')} {song.get('cue_out','')}".strip()
                track_items.append(
                    ft.Container(
                        content=ft.Column([
                            ft.Text(f"{i+1}. {song['name']}", weight="bold", size=14),
                            ft.Text(meta, color=SPOTIFY_GREEN, size=10) if meta else ft.Container(),
                        ], spacing=2),
                        padding=10,
                        # 修复：移除 border_left，改用 border
                        border=ft.border.only(left=ft.BorderSide(3, SPOTIFY_GREEN)),
                        bgcolor="#333", border_radius=4
                    )
                )
                if i < len(s['songs']) - 1:
                    track_items.append(ft.Container(width=2, height=15, bgcolor="#555", margin=ft.margin.only(left=15)))

            lv.controls.append(
                ft.Container(
                    content=ft.Column([
                        ft.Row([
                            ft.Column([
                                ft.Text(s['name'], size=18, weight="bold"),
                                ft.Text(f"{s['style']} | {s['duration']} mins", size=12, color="grey")
                            ]),
                            ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, sid=s['id']: delete_handler(sid))
                        ], alignment="spaceBetween"),
                        ft.Divider(color="#444"),
                        ft.Column(track_items, spacing=0)
                    ]),
                    bgcolor=CARD_BG, padding=15, border_radius=10
                )
            )

        return ft.Column([
            ft.Container(content=ft.Text("我的作品库", size=24, weight="bold"), padding=ft.padding.only(left=20, top=20)),
            lv
        ], expand=True)

    # 4. Library
    def build_library():
        lv = ft.ListView(expand=True, spacing=10, padding=20)
        search_tf = ft.TextField(hint_text="搜索曲库...", prefix_icon=ft.Icons.SEARCH, height=45, content_padding=10, text_size=14)

        def perform_search(e):
            q = search_tf.value
            rows = db_query("SELECT * FROM songs_library WHERE name LIKE ? LIMIT 50", (f"%{q}%",))
            lv.controls.clear()
            if not rows: lv.controls.append(ft.Text("无结果", color="grey", text_align="center"))
            
            for r in rows:
                lv.controls.append(
                    ft.Container(
                        content=ft.Column([
                            ft.Text(r['name'], weight="bold", size=15),
                            ft.Row([
                                ft.Container(content=ft.Text(r['style'].upper(), size=10, color="black"), bgcolor=SPOTIFY_GREEN, padding=3, border_radius=3),
                                ft.Text(f"{r['bpm']} BPM", size=12, color="grey"),
                                ft.Text(r['key'], size=12, color="#5dade2"),
                            ], spacing=10)
                        ], spacing=5),
                        padding=12, bgcolor=CARD_BG, border_radius=8
                    )
                )
            page.update()

        search_tf.on_change = perform_search
        perform_search(None)

        return ft.Column([
            ft.Container(content=ft.Text("全局曲库", size=24, weight="bold"), padding=ft.padding.only(left=20, top=20)),
            ft.Container(search_tf, padding=ft.padding.symmetric(horizontal=20)),
            lv
        ], expand=True)

    def route_change(route):
        page.views.clear()
        content = None
        if page.route == "/": content = build_dashboard()
        elif page.route == "/create": content = build_create()
        elif page.route == "/mysets": content = build_mysets()
        elif page.route == "/library": content = build_library()
        
        page.views.append(
            ft.View(
                page.route,
                [ft.SafeArea(content, expand=True)], 
                bgcolor=DARK_BG,
                padding=0,
                navigation_bar=nav_bar 
            )
        )
        page.update()

    def view_pop(view):
        page.views.pop()
        top_view = page.views[-1]
        page.go(top_view.route)

    page.on_route_change = route_change
    page.on_view_pop = view_pop
    page.go("/")

ft.app(target=main)