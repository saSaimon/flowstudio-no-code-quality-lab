"""Optional actual Selenium smoke of visual authoring against the isolated loopback fixture."""
import json,tempfile,sys
from pathlib import Path
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait,Select
from app import reset,serve,dbconnect
ROOT=Path(__file__).resolve().parent;out=ROOT/"runs/browser";out.mkdir(parents=True,exist_ok=True)
def get(driver,selector):return driver.find_element(By.CSS_SELECTOR,selector)
def click(driver,selector):get(driver,selector).click()
def setval(driver,selector,value):
 el=get(driver,selector);el.clear();el.send_keys(value)
def add(driver,op):
 Select(get(driver,"#new-op")).select_by_visible_text(op);click(driver,"#add-step")
def wait_status(driver,target):
 return WebDriverWait(driver,8).until(lambda d:target in get(d,"#status").text)
def choose(driver,selector,value):Select(get(driver,selector)).select_by_visible_text(value)
def snapshot(db):
 with dbconnect(db) as conn:return {"flows":conn.execute("SELECT COUNT(*) FROM flows").fetchone()[0],"orders":[dict(r) for r in conn.execute("SELECT * FROM orders")],"runs":[json.loads(r[0]) for r in conn.execute("SELECT result FROM runs")]}
options=webdriver.ChromeOptions();options.add_argument("--headless=new");options.add_argument("--window-size=1280,1000");options.add_argument("--disable-dev-shm-usage")
rows=[]
with tempfile.TemporaryDirectory(prefix="flowstudio-browser-") as tmp:
 db=Path(tmp)/"state.sqlite";reset(db)
 with serve(db) as url:
    driver=webdriver.Chrome(options=options)
    try:
        for case in ("DEFAULT-LIFECYCLE","NO-ASSERTION","VARIABLE-SUBMIT","REORDER-INVALID","SAFE-HALT"):
            reset(db);driver.get(url+"/");error=None
            try:
                if case=="NO-ASSERTION":
                    click(driver,'[data-step="2"] [data-action="delete"]');click(driver,'[data-step="1"] [data-action="delete"]')
                    click(driver,"#create");wait_status(driver,"HTTP 400");assert snapshot(db)["flows"]==0
                elif case=="REORDER-INVALID":
                    click(driver,'[data-step="0"] [data-action="down"]');click(driver,"#create");wait_status(driver,"HTTP 400");assert snapshot(db)["flows"]==0
                else:
                    if case=="VARIABLE-SUBMIT":
                        setval(driver,"#var-key","sku");setval(driver,"#var-value","BOOK");click(driver,"#add-var")
                        setval(driver,"#var-key","qty");setval(driver,"#var-value","2");choose(driver,"#var-type","number");click(driver,"#add-var")
                        add(driver,"submit");setval(driver,'[data-step="3"] [data-field="sku"]',"${sku}");setval(driver,'[data-step="3"] [data-field="qty"]',"${qty}")
                        add(driver,"assert_status");setval(driver,'[data-step="4"] [data-field="equals"]',"201")
                    if case=="SAFE-HALT":
                        setval(driver,'[data-step="2"] [data-field="contains"]',"never match")
                        add(driver,"submit");add(driver,"assert_status");setval(driver,'[data-step="4"] [data-field="equals"]',"201")
                    click(driver,"#create");wait_status(driver,"HTTP 201");click(driver,"#publish");wait_status(driver,"published");click(driver,"#run")
                    wait_status(driver,"HTTP 200 · FAIL" if case=="SAFE-HALT" else "HTTP 200 · PASS")
                    s=snapshot(db);assert len(s["runs"])==1
                    if case=="VARIABLE-SUBMIT":assert len(s["orders"])==1 and s["orders"][0]["sku"]=="BOOK" and s["orders"][0]["qty"]==2 and s["orders"][0]["total"]==14
                    else:assert len(s["orders"])==0
                    if case=="SAFE-HALT":assert s["runs"][0]["executed"]==3 and s["runs"][0]["remaining"]==2
            except Exception as e:error=type(e).__name__+": "+str(e).splitlines()[0]
            driver.save_screenshot(str(out/(case+".png")))
            rows.append({"id":"UI-"+case,"verdict":"FAIL" if error else "PASS","error":error,"status":get(driver,"#status").text,"result":get(driver,"#result").text,"persisted":snapshot(db),"screenshot":case+".png"})
        capabilities={"browser":driver.capabilities.get("browserName"),"version":driver.capabilities.get("browserVersion")}
    finally:driver.quit()
summary={"mode":"actual local headless Chrome authoring UI","cases":len(rows),"passed":sum(r["verdict"]=="PASS" for r in rows),"failed":sum(r["verdict"]=="FAIL" for r in rows),"capabilities":capabilities,"note":"Separate browser smoke; not added to core 211 logical HTTP contract count."}
(out/"browser-report.json").write_text(json.dumps({"summary":summary,"cases":rows},indent=2,ensure_ascii=False)+"\n")
print(json.dumps(summary,indent=2));sys.exit(1 if summary["failed"] else 0)
