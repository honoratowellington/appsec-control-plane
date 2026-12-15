"""Optional browser QA: requires Playwright and Chromium, no external requests."""
import json
import os
import tempfile
import threading
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from app import server

ROOT=Path(__file__).resolve().parents[1]

def main():
    with tempfile.TemporaryDirectory() as temp:
        server.DB=str(Path(temp)/'qa.db');server.TENANTS={'demo':{'password':'qa-only-not-a-real-password-12345'}};server.AUTH_FAILURES.clear();server.init()
        http=server.BoundedServer(('127.0.0.1',0),server.Handler);thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
        url=f'http://127.0.0.1:{http.server_port}'
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox'])
                context=browser.new_context(viewport={'width':1440,'height':1050},http_credentials={'username':'demo','password':server.TENANTS['demo']['password']},accept_downloads=True)
                page=context.new_page();errors=[];page.on('pageerror',lambda exc:errors.append(str(exc)))
                page.goto(url);expect(page.locator('main')).to_have_attribute('aria-busy','false')
                page.locator('summary').click();page.locator('#projectname').fill('API de pagamentos');page.get_by_role('button',name='Criar projeto').click();expect(page.locator('#status')).to_have_text('Projeto criado.')
                page.locator('#report').set_input_files(str(ROOT/'examples/block.json'));page.locator('#upload button').click();expect(page.locator('#gate-state')).to_have_text('Bloqueio indicado');expect(page.locator('#rows tr')).to_have_count(3);expect(page.locator('main')).to_have_attribute('aria-busy','false')
                page.locator('#filter').select_option('CRITICAL');expect(page.locator('#rows tr')).to_have_count(1);page.locator('#filter').select_option('');page.locator('#search').fill('CVE-2099');expect(page.locator('#rows tr')).to_have_count(1);page.locator('#search').fill('');page.locator('#module-filter').select_option('IAC');expect(page.locator('#rows tr')).to_have_count(1);page.locator('#module-filter').select_option('')
                page.on('dialog',lambda d:d.accept());page.locator('#rotate').click();expect(page.locator('#token')).to_be_visible();assert len(page.locator('#token').inner_text())==43;page.locator('#hide-token').click();expect(page.locator('#token')).to_be_hidden();assert page.locator('#token').inner_text()==''
                with page.expect_download() as download:page.locator('#export').click()
                assert download.value.suggested_filename=='weekly-review.json';assert json.loads(Path(download.value.path()).read_text())['blocked_scans']==1
                page.locator('summary').click();page.locator('#overview').scroll_into_view_if_needed();page.evaluate('window.scrollTo(0,0)')
                screenshot=os.getenv('QA_SCREENSHOT');
                if screenshot:page.screenshot(path=screenshot,full_page=True)
                print('PASS desktop: create, import, gate, filters, token rotation/hide, weekly export')
                # Stored XSS regression: synthetic input remains literal text, never DOM markup.
                d=json.loads((ROOT/'examples/block.json').read_text());d['revision']='xss-regression';d['reports'][0]['data']['Results'][0]['Vulnerabilities'][0]['PkgName']='<img src=x onerror=window.qaXss=1>'
                fp=Path(temp)/'xss.json';fp.write_text(json.dumps(d));page.locator('#report').set_input_files(str(fp));page.locator('#upload button').click();expect(page.locator('#rows')).to_contain_text('<img src=x onerror=window.qaXss=1>');assert page.locator('#rows img').count()==0;assert page.evaluate('window.qaXss===undefined')
                print('PASS stored XSS regression: text rendered literally')
                page.set_viewport_size({'width':390,'height':844});page.evaluate('window.scrollTo(0,0)');assert page.evaluate('document.documentElement.scrollWidth <= innerWidth');expect(page.locator('#projects')).to_be_visible();assert not errors,errors
                mobile=os.getenv('QA_MOBILE_SCREENSHOT');
                if mobile:page.screenshot(path=mobile,full_page=True)
                print('PASS mobile 390px: no document horizontal overflow; no JavaScript errors')
                browser.close()
        finally:http.shutdown();http.server_close();thread.join()
if __name__=='__main__':main()
