import tkinter as tk
from tkinter import Toplevel, Text, Scrollbar, messagebox
from PIL import Image, ImageTk
import pygame
import json
import os
from datetime import datetime

# --- 初始化音频引擎 ---
pygame.mixer.init()

# --- 全局常量和变量 ---
NUM_SAVE_SLOTS = 4              # 存档槽数量
current_label = "start"         # 当前场景标签
current_bgm = None              # 当前播放的 BGM 文件名
dialogue_history = []           # 对话回看历史记录
current_next_command = None     # 【点击前进核心】存储画布点击后要执行的下一个命令
menu_frame = None               # 菜单框架引用 (用于开始界面)
story_script = {}               # 故事脚本数据 (由外部文件加载)          

# 菜单背景图、bgm路径
MENU_BG_PATH = 'assets/background/menu.png'
MENU_BGM_PATH = 'assets/bgm/th07_01.mp3'

pygame.mixer.music.load(MENU_BGM_PATH)
pygame.mixer.music.play(-1)

# --- 故事数据加载 ---
try:
    story_path = os.path.join(os.path.dirname(__file__), "story.json")
    if os.path.exists(story_path):
        with open(story_path, "r", encoding="utf-8") as f:
            loaded = json.load(f)
            if isinstance(loaded, dict) and loaded:
                story_script = loaded
            else:
                print("警告: story.json 格式不正确，顶级元素必须是 JSON 对象 ({}).")
    else:
        print("提示: 未找到 story.json，请创建文件并添加故事内容。")
except Exception as e:
    print(f"警告: 读取 story.json 失败。错误: {e}")


# --- 核心功能 (图像加载/清空选项) ---
def load_image(path, size=None):
    """加载图片文件，如果找不到则返回灰色占位图"""
    try:
        image = Image.open(path)
        if size:
            image = image.resize(size, Image.Resampling.LANCZOS)
        return ImageTk.PhotoImage(image)
    except FileNotFoundError:
        print(f"警告: 找不到图片 {path}。")
        image = Image.new('RGB', size if size else (100, 100), color='grey')
        return ImageTk.PhotoImage(image)

def clear_choices():
    """清除当前选项框架中的所有按钮"""
    for widget in choice_frame.winfo_children():
        widget.destroy()


# --- 存档/读档 核心逻辑 (不变) ---
def get_slot_filename(slot_number):
    """根据槽号返回标准文件名"""
    return f"save_slot_{slot_number}.json"

def get_slot_metadata(slot_number):
    """尝试读取存档槽的元数据 (时间/场景文本) 用于菜单显示"""
    filename = get_slot_filename(slot_number)
    try:
        with open(filename, "r", encoding="utf-8") as f:
            data = json.load(f)
            timestamp = data.get("metadata", {}).get("timestamp", "未知时间")
            scene_text = data.get("metadata", {}).get("scene_text", "...")
            display_text = f"槽 {slot_number}\n{timestamp}\n{scene_text[:30]}..." 
            return display_text
    except (FileNotFoundError, json.JSONDecodeError):
        return f"槽 {slot_number}\n[ 空插槽 ]"

def make_modal_window(title):
    """创建一个标准的模态窗口"""
    window = Toplevel(root)
    window.title(title)
    window.geometry("400x450")
    window.configure(bg="#111111")
    window.transient(root)
    window.grab_set()
    return window

def open_save_screen():
    """打开存档菜单"""
    save_window = make_modal_window("存档")
    
    def on_save(slot, button_widget):
        save_game_to_slot(slot, button_widget)

    for i in range(1, NUM_SAVE_SLOTS + 1):
        metadata = get_slot_metadata(i)
        btn = tk.Button(save_window, text=metadata, 
                         bg="#333", fg="white", font=("微软雅黑", 12),
                         height=4, width=50, justify="left", padx=10,
                         wraplength=380) 
        btn.config(command=lambda slot=i, b=btn: on_save(slot, b))
        btn.pack(pady=5, padx=10)

def open_load_screen():
    """打开读档菜单"""
    load_window = make_modal_window("读档")

    def on_load(slot, window):
        if messagebox.askyesno("确认读档", f"确定要读取 槽 {slot} 吗？"):
            load_game_from_slot(slot, window)

    for i in range(1, NUM_SAVE_SLOTS + 1):
        metadata = get_slot_metadata(i)
        btn = tk.Button(load_window, text=metadata, 
                         bg="#333", fg="white", font=("微软雅黑", 12),
                         height=4, width=50, justify="left", padx=10,
                         wraplength=380)
        
        if "[ 空插槽 ]" in metadata:
            btn.config(state="disabled", bg="#222")
        else:
            btn.config(command=lambda slot=i, win=load_window: on_load(slot, win))
            
        btn.pack(pady=5, padx=10)

def save_game_to_slot(slot_number, button_to_update):
    """将当前状态保存到指定的槽位"""
    filename = get_slot_filename(slot_number)
    
    save_data = {
        "gamestate": {
            "current_label": current_label,
            "dialogue_history": dialogue_history
        },
        "metadata": {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "scene_text": dialogue_label.cget("text")
        }
    }
    
    try:
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(save_data, f, ensure_ascii=False, indent=4)
        
        name_label.config(text="系统")
        dialogue_label.config(text=f"游戏已保存到 槽 {slot_number}。")
        
        new_metadata = get_slot_metadata(slot_number)
        button_to_update.config(text=new_metadata)
        
    except Exception as e:
        name_label.config(text="系统")
        dialogue_label.config(text=f"保存失败: {e}")

def load_game_from_slot(slot_number, window_to_close):
    """从指定的槽位加载游戏状态，成功后切换到游戏界面"""
    global current_label, dialogue_history, current_bgm, menu_frame
    filename = get_slot_filename(slot_number)
    
    try:
        with open(filename, "r", encoding="utf-8") as f:
            save_data = json.load(f)
            
        gamestate = save_data.get("gamestate")
        if not gamestate:
            raise ValueError("存档数据格式不正确。")
            
        loaded_label = gamestate.get("current_label")
        loaded_history = gamestate.get("dialogue_history")
        
        if loaded_label and loaded_label in story_script:
            # 恢复状态
            current_label = loaded_label
            dialogue_history = loaded_history if loaded_history else []
            current_bgm = None
            
            # 确保主菜单框架被移除
            if menu_frame:
                menu_frame.place_forget()

            # 确保游戏UI可见
            setup_game_ui()
            
            # 加载场景
            show_scene(current_label)
            
            # 关闭读档窗口
            window_to_close.destroy()
        else:
            messagebox.showerror("读档失败", "存档文件无效或场景数据已损坏。")

    except Exception as e:
        messagebox.showerror("读档失败", f"读档时发生错误: {e}")


# ---  回看 (Backlog) 功能   ---
def show_backlog():
    """打开对话历史回看窗口"""
    backlog_window = make_modal_window("对话回看 (Backlog)")
    backlog_window.geometry("500x400")
    
    scrollbar = Scrollbar(backlog_window)
    scrollbar.pack(side="right", fill="y")
    
    text_widget = Text(backlog_window, wrap="word", 
                       yscrollcommand=scrollbar.set, 
                       bg="black", fg="white", font=("微软雅黑", 12),
                       padx=10, pady=10)
    text_widget.pack(expand=True, fill="both")
    scrollbar.config(command=text_widget.yview)

    # 标签配置
    text_widget.tag_configure("name_tag", font=("微软雅黑", 14, "bold"), foreground="#40E0D0")
    text_widget.tag_configure("dialogue_tag", font=("微软雅黑", 12), foreground="white", lmargin1=20, lmargin2=20) 

    # 插入历史记录
    for name, line in dialogue_history:
        text_widget.insert("end", f"{name}\n", "name_tag")
        text_widget.insert("end", f"{line}\n\n", "dialogue_tag")
        
    text_widget.see("end")
    text_widget.config(state="disabled")


# --- 游戏界面/菜单 切换功能  ---

def setup_game_ui():
    """显示游戏运行时所需的UI元素 (系统按钮和对话框)"""
    dialogue_frame.place(x=0, y=450, relwidth=1.0)
    system_frame.place(x=0, y=0, relwidth=1.0, height=40)

def start_new_game():
    """开始新游戏，隐藏菜单并显示第一个场景"""
    global current_label, dialogue_history, current_bgm
    
    if menu_frame:
        menu_frame.place_forget()
        
    setup_game_ui()
    
    # 重置游戏状态
    current_label = "start"
    dialogue_history = []
    current_bgm = None
    
    show_scene(current_label)

def show_main_menu():
    """显示游戏开始主菜单"""
    global menu_frame
    
    # 确保游戏UI被隐藏
    dialogue_frame.place_forget()
    system_frame.place_forget()
    
    # 清空画布
    canvas.delete("all")
    canvas.create_image(0, 0, image=menu_bg_ref, anchor="nw", tags="menu_bg")
    
    # 1. 菜单框架
    menu_frame = tk.Frame(root, bg="black")
    menu_frame.place(relx=0.5, rely=0.5, anchor="center")
    
    # 2. 标题
    tk.Label(menu_frame, text="nvtK", 
             bg="black", fg="white", font=("微软雅黑", 24, "bold")).pack(pady=20)

    # 3. 按钮
    btn_start = tk.Button(menu_frame, text="新游戏", command=start_new_game, 
                          bg="#333", fg="white", font=("微软雅黑", 16), width=20, height=2)
    btn_load = tk.Button(menu_frame, text="读档", command=open_load_screen, 
                         bg="#333", fg="white", font=("微软雅黑", 16), width=20, height=2)
    btn_quit = tk.Button(menu_frame, text="退出", command=root.quit, 
                         bg="#333", fg="white", font=("微软雅黑", 16), width=20, height=2)
    
    btn_start.pack(pady=10)
    btn_load.pack(pady=10)
    btn_quit.pack(pady=10)


# --- 核心游戏引擎 (show_scene) ---

def show_scene(label):
    """
    【核心游戏引擎】
    根据标签加载并显示一个场景，负责所有状态和视觉更新。
    """
    global current_label, current_bgm, current_next_command
    current_label = label

    # 0. 清除上一场景的选项，并隐藏选项框
    clear_choices()
    choice_frame.place_forget() 

    # 1. 获取场景数据
    scene = story_script.get(label)
    if not scene:
        print(f"错误: 找不到场景标签 '{label}'")
        return

    # 2. 更新音频
    new_bgm = scene.get("bgm")
    if new_bgm and new_bgm != current_bgm:
        try:
            pygame.mixer.music.load('assets/bgm/' + new_bgm)
            pygame.mixer.music.play(-1)
            current_bgm = new_bgm
        except Exception as e:
            print(f"警告: 无法加载 BGM 文件 '{new_bgm}'。将跳过播放。错误: {e}")
            pygame.mixer.music.stop()
            current_bgm = None
    elif not new_bgm and "bgm" in scene: # 场景要求停止 BGM
        pygame.mixer.music.stop()
        current_bgm = None

    # 3. 视觉元素更新
    if scene.get("background"):
        bg_img = load_image('assets/background/' + scene["background"], (800, 600))
        canvas.delete("bg")
        canvas.create_image(0, 0, image=bg_img, anchor="nw", tags="bg")
        canvas.bg_image_ref = bg_img

    canvas.delete("sprite")
    if scene.get("sprite"):
        sprite_img = load_image('assets/sprites/' + scene["sprite"])
        canvas.create_image(400, 300, image=sprite_img, anchor="center", tags="sprite")
        canvas.sprite_image_ref = sprite_img

    # 4. 对话更新
    char_name = scene.get("character", "")
    dialog_text = scene.get("dialogue", "")
    
    name_label.config(text=char_name)
    dialogue_label.config(text=dialog_text)

    # 记录对话历史
    if char_name and dialog_text:
        if not dialogue_history or dialogue_history[-1] != (char_name, dialog_text):
            dialogue_history.append((char_name, dialog_text))

    # 5. 故事流处理
    next_button.pack_forget() # 确保“下一句”按钮始终隐藏
    
    if "choices" in scene:
        # 存在选项：禁用点击前进，显示选项框
        current_next_command = None 
        choice_frame.place(relx=0.5, rely=0.45, anchor="center", width=400) 
        
        for (text, target_label) in scene["choices"]:
            cmd = lambda t=target_label: show_scene(t)
            btn = tk.Button(choice_frame, text=text, command=cmd,
                             bg="#222222", fg="white", font=("微软雅黑", 14),
                             padx=10, pady=5)
            btn.pack(pady=5, fill="x")
            
    elif "next" in scene:
        # 存在下一句：设置全局命令，允许点击前进
        current_next_command = lambda: show_scene(scene["next"]) 
        next_button.config(command=current_next_command) 
        
    else:
        # 故事结束：设置返回主菜单的命令
        current_next_command = show_main_menu 
        
        # 优化提示：直接在对话框中显示“返回主菜单”提示
        name_label.config(text="系统提示")
        dialogue_label.config(text="故事已结束。\n点击画面任意位置返回主菜单。", 
                              fg="yellow")
        next_button.config(command=current_next_command)


# --- 点击处理函数 ---
def handle_click(event):
    """处理画布点击事件，执行下一句命令（如果存在）"""
    global current_next_command
    if current_next_command:
        current_next_command()


# --- GUI 设置 ---

root = tk.Tk()
root.title("我的 Tkinter 视觉小说")
root.geometry("800x600")

try:
    # 尝试加载自定义菜单背景图，并缩放至 800x600
    menu_bg_ref = load_image(MENU_BG_PATH, (800, 600))
    # 检查是否是占位图 (如果是，load_image会打印警告，但这里继续使用它)
except Exception:
    # 如果 load_image 本身报错 (比如路径/PIL问题)，则使用纯黑色占位符
    menu_bg_img = Image.new('RGB', (800, 600), color='black') 
    menu_bg_ref = ImageTk.PhotoImage(menu_bg_img)
    print(f"致命警告: 无法创建菜单背景，请确保文件 '{MENU_BG_PATH}' 存在。")

canvas = tk.Canvas(root, width=800, height=600, bg="black")
canvas.pack()
canvas.bind("<Button-1>", handle_click) # 绑定画布点击事件

# 1. 系统按钮框架 (初始隐藏)
system_frame = tk.Frame(root, bg="#111111")
system_frame.place(x=0, y=0, relwidth=1.0, height=40)

save_button = tk.Button(system_frame, text="存档", command=open_save_screen, bg="#333", fg="white")
save_button.pack(side="left", padx=10, pady=5)
load_button = tk.Button(system_frame, text="读档", command=open_load_screen, bg="#333", fg="white")
load_button.pack(side="left", padx=5, pady=5)
backlog_button = tk.Button(system_frame, text="回看", command=show_backlog, bg="#333", fg="white")
backlog_button.pack(side="right", padx=10, pady=5)

# 2. 选项框架 (初始隐藏)
choice_frame = tk.Frame(root, bg="")
choice_frame.place(relx=0.5, rely=0.45, anchor="center", width=400) 

# 3. 对话框框架 (初始隐藏)
dialogue_frame = tk.Frame(root, bg="#000000", height=150, padx=20, pady=20)
dialogue_frame.place(x=0, y=450, relwidth=1.0) 
dialogue_frame.pack_propagate(False)

name_label = tk.Label(dialogue_frame, text="", bg="#000000", fg="white", font=("微软雅黑", 16, "bold"))
name_label.pack(anchor="nw")

dialogue_label = tk.Label(dialogue_frame, text="", bg="#000000", fg="white", font=("微软雅黑", 14), 
                           wraplength=760, justify="left")
dialogue_label.pack(anchor="w", pady=5)

# 4. next_button (逻辑载体，永不显示)
next_button = tk.Button(dialogue_frame, text="下一句 >", 
                         bg="#333333", fg="white", font=("微软雅黑", 12))


# --- 启动游戏 ---
if story_script:
    show_main_menu() # 【关键】启动主菜单
else:
    # 脚本加载失败的提示处理
    name_label.config(text="【致命错误】", fg="red")
    dialogue_label.config(text="无法加载故事脚本，请检查 story.json 文件。", fg="red")
    setup_game_ui() # 确保能显示错误信息
    root.after(5000, root.quit) # 5秒后退出


root.mainloop()

# --- 退出时清理 ---
pygame.mixer.quit()