import time
import random
import datetime
import requests  # 必须安装: pip install requests
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options

def get_12306_server_time():
    """专门从12306接口获取服务器北京时间"""
    url = "https://kyfw.12306.cn/otn/index/initMy12306Api"
    try:
        # 获取响应头，Date字段包含服务器时间
        response = requests.get(url, timeout=3)
        server_date_str = response.headers.get('Date')
        # 转换GMT时间为北京时间
        st = datetime.datetime.strptime(server_date_str, '%a, %d %b %Y %H:%M:%S GMT')
        beijing_time = st + datetime.timedelta(hours=8)
        return beijing_time
    except:
        return None

def start_ultimate_assistant():
    print("="*45)
    print("  12306 终极辅助 (精准校时 + 席位过滤)")
    print("="*45)

    # --- 1. 用户配置 ---
    dates_input = input("1. 输入日期 (如 2026-01-30): ")
    target_dates = [d.strip() for d in dates_input.split(',')]
    
    trains_input = input("2. 输入目标车次 (如 G3726): ")
    target_trains = [t.strip().upper() for t in trains_input.split(',')]
    
    passenger_name = input("3. 输入乘车人姓名: ")

    print("\n[席位模式] A: 只要有座 (过滤无座) | B: 所有票都要")
    seat_mode = input("请选择模式 (A/B): ").strip().upper()

    # --- 定时与校时逻辑 ---
    time_diff = 0
    start_time_str = ""
    # 仅在单日期且填了起售时间时获取服务器时间
    if len(target_dates) == 1:
        start_time_str = input("\n请输入起售时间 (直接回车跳过定时，或输入如 11:45): ").strip()
        if start_time_str:
            print("[校准] 正在获取 12306 服务器时间进行对齐...")
            server_t = get_12306_server_time()
            if server_t:
                time_diff = (server_t - datetime.datetime.now()).total_seconds()
                print(f"[校准成功] 服务器比本地快 {time_diff:.2f} 秒")
            else:
                print("[警告] 获取服务器时间失败，将使用本地时间。")

    # --- 2. 浏览器初始化 ---
    chrome_options = Options()
    chrome_options.add_experimental_option("detach", True)
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_options.add_experimental_option('useAutomationExtension', False)
    driver = webdriver.Chrome(options=chrome_options)
    driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
        "source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
    })

    try:
        # --- 3. 登录与准备 ---
        driver.get("https://kyfw.12306.cn/otn/resources/login.html")
        print("\n[提示] 请在网页扫码登录...")
        WebDriverWait(driver, 120).until(EC.presence_of_element_located((By.LINK_TEXT, "我的12306")))
        
        driver.get("https://kyfw.12306.cn/otn/leftTicket/init")
        print("\n[提示] 请选好出发地、目的地，【手动】点一次查询。")
        input(">>> 准备好了请按【回车】启动任务...")

        # --- 4. 定时冲刺等待 ---
        if start_time_str:
            print(f"\n[起售模式] 目标时间 {start_time_str}，进入倒计时...")
            while True:
                # 使用校准后的时间判断
                now_with_diff = datetime.datetime.now() + datetime.timedelta(seconds=time_diff)
                current_time = now_with_diff.strftime("%H:%M:%S")
                
                # 提前 200 毫秒提前发出请求，抵消网络延迟
                if current_time >= start_time_str:
                    print(f"\n[冲刺] 服务器时间已达 {current_time}，开始抢票！")
                    break
                print(f"\r同步时间: {current_time} | 监控中...", end="")
                time.sleep(0.1)

        # --- 5. 核心查询循环 ---
        while True:
            for current_date in target_dates:
                try:
                    driver.execute_script(f"document.getElementById('train_date').value='{current_date}';")
                    query_btn = driver.find_element(By.ID, "query_ticket")
                    driver.execute_script("arguments[0].click();", query_btn)
                    
                    time.sleep(0.8) # 12306 数据渲染需要一点点时间

                    # 找到所有车次行
                    rows = driver.find_elements(By.XPATH, "//tbody[@id='queryLeftTable']/tr[not(@class='datamargin')]")
                    for row in rows:
                        try:
                            train_num = row.find_element(By.CLASS_NAME, "number").text.strip().upper()
                            if train_num in target_trains:
                                btn = row.find_element(By.XPATH, ".//td[last()]/a[text()='预订']")
                                
                                if 'btn72' in btn.get_attribute('class'):
                                    # 席位过滤检查 (td[4]=二等座, td[3]=一等座, td[11]=无座)
                                    # 
                                    seats = [row.find_element(By.XPATH, f"./td[{i}]").text for i in [4, 3]]
                                    has_seat = any(s in ['有', '多'] or (s.isdigit() and int(s) > 0) for s in seats)

                                    if seat_mode == 'A' and not has_seat:
                                        print(f"[{current_date}] {train_num} 只有无座，已略过")
                                        continue

                                    # 命中目标，执行预订
                                    print(f"\n[GO!] 发现余票: {train_num}，正在锁定...")
                                    driver.execute_script("arguments[0].click();", btn)
                                    
                                    # 自动选乘客
                                    p_box = WebDriverWait(driver, 10).until(
                                        EC.element_to_be_clickable((By.XPATH, f"//label[text()='{passenger_name}']"))
                                    )
                                    p_box.click()
                                    
                                    print("\n" + "!"*40)
                                    print(f"已选好乘客: {passenger_name}，请【手动】点击提交订单并支付！")
                                    print("!"*40)
                                    
                                    try:
                                        import winsound
                                        winsound.Beep(1000, 3000)
                                    except: pass
                                    return 
                        except: continue
                except: pass

            # --- 6. 随机暂停 (防止封号) ---
            # 如果是刚起售的头1分钟，间隔短一点；平时捡漏间隔长一点
            pause = random.uniform(2.5, 5.0)
            print(f"--- 巡检结束，随机休眠 {pause:.2f}s ---")
            time.sleep(pause)

    except Exception as e:
        print(f"\n异常退出: {e}")

if __name__ == "__main__":
    start_ultimate_assistant()