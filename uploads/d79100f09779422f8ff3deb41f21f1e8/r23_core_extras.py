"""Additional independent R2.1 CORE DOM matrix; imported by core_dom_reviewer.

Uses real WebDriver clicks, file inputs and real loopback HTTP. No window.open
interception, fetch replacement, VM fixture or replacement CORE implementation.
The sole optional platform-fault case is explicitly identified in its evidence.
"""
import base64


PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a6r8AAAAASUVORK5CYII=')


def run_extra(r):
    from selenium.webdriver.common.by import By

    def dialog(label):
        return r.wait(lambda: r.driver.find_element(By.CSS_SELECTOR, '[role="dialog"][aria-label="' + label + '"]'))

    def close_dialog(label):
        d = dialog(label)
        d.find_element(By.CSS_SELECTOR, 'button[aria-label="Закрыть"]').click()
        r.pause(.12)

    def start_promo():
        r.tab('Акции к праздникам')
        r.click('Сохранить')

    def confirm_cancel(cid):
        r.open(cid); r.f.add('promo_save', response='confirm_required', commit=False)
        start_promo(); d = dialog('Код из письма')
        r.check('actual_core_confirmation_mounted', len(d.find_elements(By.CSS_SELECTOR, 'input[autocomplete="one-time-code"]')) == 1)
        r.check('no_hidden_code_or_business_retry', r.f.count('code_send') == 0 and r.f.count('code_check') == 0 and r.f.count('promo_save') == 1)
        r.click('Отмена', scope=d); r.wait(lambda: not r.driver.find_elements(By.CSS_SELECTOR, '[role="dialog"][aria-label="Код из письма"]'))
        r.tab('Пульт'); r.cap_value(2); r.click('Сохранить правила'); r.wait(lambda: r.f.count('cap_save') == 1)
        r.check('confirmation_cancel_releases_shared_write_counter', r.f.count('cap_save') == 1)
        r.check('cancel_did_not_repeat_promo', r.f.count('promo_save') == 1)
    r.new_case('CORE12_confirmation_cancel_releases_counter', confirm_cancel)

    def confirm_success(cid):
        r.open(cid); r.f.add('promo_save', response='confirm_required', commit=False)
        start_promo(); d = dialog('Код из письма')
        d.find_element(By.CSS_SELECTOR, 'input[autocomplete="one-time-code"]').send_keys('000000')
        r.click('Войти', scope=d)
        r.wait(lambda: r.f.count('promo_save') == 2)
        r.wait(lambda: not r.driver.find_elements(By.CSS_SELECTOR, '[role="dialog"][aria-label="Код из письма"]'))
        r.pause(.2); r.tab('Пульт'); r.cap_value(2); r.click('Сохранить правила'); r.wait(lambda: r.f.count('cap_save') == 1)
        r.check('actual_core_check_then_single_owned_retry', r.f.count('code_check') == 1 and r.f.count('promo_save') == 2)
        r.check('successful_confirmed_action_releases_counter', r.f.count('cap_save') == 1)
    r.new_case('CORE13_confirmation_success_single_retry', confirm_success)

    def confirm_dispose(cid):
        r.open(cid); r.f.add('promo_save', response='confirm_required', commit=False)
        start_promo(); dialog('Код из письма')
        # Exercise the exact public CORE router while its real code dialog is
        # mounted. No synthetic screen renderer and no call into plugin closure.
        r.js('VSDash.go("outside")')
        r.wait(lambda: r.js('return VSDash.state.screen') == 'outside')
        r.wait(lambda: not r.driver.find_elements(By.CSS_SELECTOR, '[role="dialog"][aria-label="Код из письма"]'))
        r.menu('anim'); r.wait(r.cap_ready); r.cap_value(2); r.click('Сохранить правила'); r.wait(lambda: r.f.count('cap_save') == 1)
        r.check('owner_lost_disposes_real_confirmation', not r.driver.find_elements(By.CSS_SELECTOR, '[role="dialog"][aria-label="Код из письма"]'))
        r.check('no_confirm_retry_after_owner_lost', r.f.count('promo_save') == 1 and r.f.count('code_check') == 0)
        r.check('shared_counter_not_leaked_by_owner_disposal', r.f.count('cap_save') == 1)
        r.observe(route_change_method='exact VSDash.go public router; overlay still owned by actual CORE')
    r.new_case('CORE14_confirmation_owner_dispose_counter', confirm_dispose)

    def confirm_exception(cid):
        r.open(cid); p = r.f.add('promo_save', hold=True, response='confirm_required', commit=False)
        start_promo(); r.wait(p.started.is_set)
        # One native-platform failure at the first DIV creation in codeDialog.
        # All product source bytes and CORE functions remain unmodified.
        r.js('''window.__nativeCreateElement=Document.prototype.createElement;
window.__platformFaultCount=0;
Document.prototype.createElement=function(name){
 if(String(name).toLowerCase()==='div'){
  Document.prototype.createElement=window.__nativeCreateElement;
  window.__platformFaultCount++;throw new DOMException('Synthetic isolated DOM creation fault','InvalidStateError');
 }
 return window.__nativeCreateElement.apply(this,arguments);
};''')
        try:
            r.settle(p); r.wait(lambda: r.js('return __platformFaultCount') == 1)
        finally:
            r.js('if(window.__nativeCreateElement)Document.prototype.createElement=window.__nativeCreateElement')
        r.pause(.2); r.tab('Пульт'); r.cap_value(2); r.click('Сохранить правила'); r.wait(lambda: r.f.count('cap_save') == 1)
        r.check('one_injected_platform_fault_observed', r.js('return __platformFaultCount') == 1)
        r.check('core_dialog_exception_releases_shared_counter', r.f.count('cap_save') == 1)
        r.check('exception_does_not_retry_promo', r.f.count('promo_save') == 1)
        r.observe(fault_injection='One Document.createElement DIV exception; wrapper restored immediately. No fetch or CORE implementation replacement.')
    r.new_case('CORE15_confirmation_dom_exception_counter', confirm_exception, 'explicit_platform_fault_injection')

    def create_file(name, content):
        path = r.root / name; path.write_bytes(content)
        return path

    def begin_upload(path, title='Fixture image'):
        r.click('Загрузить')
        d = dialog('Загрузить в Медиатеку')
        d.find_element(By.CSS_SELECTOR, 'input[type="file"]').send_keys(str(path))
        d.find_element(By.CSS_SELECTOR, 'input[aria-label="Название"]').send_keys(title)
        r.click('Загрузить', scope=d)
        return d

    def parallel_media(cid):
        r.open(cid); path = create_file('fixture_parallel.png', PNG)
        r.tab('Медиатека')
        first = r.f.add('media_upload', hold=True); begin_upload(path, 'First fixture'); r.wait(first.started.is_set)
        close_dialog('Загрузить в Медиатеку')
        second = r.f.add('media_upload', hold=True); begin_upload(path, 'Second fixture'); r.wait(second.started.is_set)
        r.check('two_real_parallel_multipart_posts', r.f.count('media_upload') == 2 and r.f.pending_server_writes == 2)
        r.check('both_real_files_in_multipart', first.payload.get('has_file_field') and second.payload.get('has_file_field'))
        close_dialog('Загрузить в Медиатеку'); r.tab('Пульт'); r.click('Сохранить правила'); r.pause()
        r.check('cap_blocked_while_two_media_requests_pending', r.f.count('cap_save') == 0)
        r.settle(first); r.click('Сохранить правила'); r.pause()
        r.check('first_media_completion_does_not_clear_second_counter', r.f.count('cap_save') == 0 and not second.finished.is_set())
        r.settle(second); r.cap_value(2); r.click('Сохранить правила'); r.wait(lambda: r.f.count('cap_save') == 1)
        r.check('cap_allowed_only_after_both_media_settle', r.f.count('cap_save') == 1)
    r.new_case('CORE16_two_parallel_media_uploads_counter', parallel_media)

    def media_remount(cid):
        r.open(cid); path = create_file('fixture_remount.png', PNG)
        r.tab('Медиатека'); p = r.f.add('media_upload', hold=True); begin_upload(path); r.wait(p.started.is_set)
        close_dialog('Загрузить в Медиатеку'); r.menu('outside'); r.menu('anim'); r.wait(r.cap_ready)
        r.click('Сохранить правила'); r.pause()
        r.check('media_counter_shared_across_real_core_mounts', r.f.count('cap_save') == 0 and r.f.pending_server_writes == 1)
        r.settle(p); r.cap_value(2); r.click('Сохранить правила'); r.wait(lambda: r.f.count('cap_save') == 1)
        r.check('stale_media_completion_releases_counter', r.f.count('cap_save') == 1)
    r.new_case('CORE17_media_inflight_screen_reopen', media_remount)

    def media_http_failure(cid):
        r.open(cid); path = create_file('fixture_http.png', PNG)
        r.tab('Медиатека'); p = r.f.add('media_upload', status=500, commit=False); begin_upload(path); r.wait(p.finished.is_set)
        r.wait(lambda: 'Synthetic HTTP error' in dialog('Загрузить в Медиатеку').text)
        close_dialog('Загрузить в Медиатеку'); r.tab('Пульт'); r.cap_value(2); r.click('Сохранить правила'); r.wait(lambda: r.f.count('cap_save') == 1)
        r.check('http_error_releases_media_counter', r.f.count('cap_save') == 1)
        r.check('failed_media_fixture_not_committed', not r.f.state['media'])
    r.new_case('CORE18_media_http_exception_counter', media_http_failure)

    def media_badfile(cid):
        r.open(cid); path = create_file('fixture_rejected.png', b'not a PNG, WebP or JPEG')
        r.tab('Медиатека'); begin_upload(path)
        r.wait(lambda: 'по содержимому' in dialog('Загрузить в Медиатеку').text)
        r.check('real_sniff_rejects_before_post', r.f.count('media_upload') == 0)
        close_dialog('Загрузить в Медиатеку'); r.tab('Пульт'); r.cap_value(2); r.click('Сохранить правила'); r.wait(lambda: r.f.count('cap_save') == 1)
        r.check('early_async_validation_error_releases_counter', r.f.count('cap_save') == 1)
    r.new_case('CORE19_media_sniff_exception_counter', media_badfile)

    def media_invalid_response(cid):
        r.open(cid); path = create_file('fixture_invalid_response.png', PNG)
        r.tab('Медиатека'); p = r.f.add('media_upload', response='malformed'); begin_upload(path); r.wait(p.finished.is_set)
        r.wait(lambda: 'некорректный ответ' in dialog('Загрузить в Медиатеку').text)
        close_dialog('Загрузить в Медиатеку'); r.tab('Пульт'); r.cap_value(2); r.click('Сохранить правила'); r.wait(lambda: r.f.count('cap_save') == 1)
        r.check('accept_exception_does_not_leak_media_counter', r.f.count('cap_save') == 1)
        r.observe(media_commit_unknown_scope='Malformed media response does not create a capUncertain barrier; the new shared media counter protects only the in-flight interval.')
    r.new_case('CORE20_media_invalid_response_counter', media_invalid_response)

    def pending_blocks_test(cid):
        r.open(cid); p = r.f.add('cap_save', hold=True)
        r.cap_value(2); r.click('Сохранить правила'); r.wait(p.started.is_set)
        r.check('mutating_preview_controls_removed_during_cap', not r.buttons('Показать мне'))
        r.pause(.25)
        r.check('test_link_blocked_by_cap_pending', r.f.count('test_link') == 0)
        r.check('no_popup_during_pending_cap', len(r.driver.window_handles) == 1)
        r.settle(p)
    r.new_case('CORE21_test_link_blocked_by_cap_pending', pending_blocks_test)

    def late_link(cid, mode):
        r.open(cid); p = r.f.add('test_link', hold=True)
        r.click('Показать мне'); r.wait(p.started.is_set)
        if mode == 'tab':
            r.tab('Праздники и сезоны')
        else:
            r.menu('outside')
        r.settle(p); r.pause(.3)
        r.check('late_link_does_not_open_window', len(r.driver.window_handles) == 1)
        r.check('one_original_link_request_only', r.f.count('test_link') == 1)
        r.check('no_preview_navigation', not any(x['case_id'] == cid and x['event'] == 'preview_navigation' for x in r.f.timeline))
    r.new_case('CORE22_test_link_late_after_tab_change', lambda cid: late_link(cid, 'tab'))
    r.new_case('CORE23_test_link_late_after_screen_dispose', lambda cid: late_link(cid, 'dispose'))

    def popup(cid, path, preview_mode='valid'):
        r.open(cid)
        r.f.link_url = path + '?vs_anim_preview=1#vs_anim_test=' + r.f.token
        r.f.preview_mode = preview_mode
        r.js("localStorage.setItem('vsAnim',JSON.stringify({fixture:true,n:99}));sessionStorage.setItem('vsAnimV',JSON.stringify({fixture:true,n:99}));")
        before = set(r.driver.window_handles); r.click('Показать мне')
        r.wait(lambda: len(set(r.driver.window_handles)-before) == 1)
        target = (set(r.driver.window_handles)-before).pop(); r.driver.switch_to.window(target)
        r.wait(lambda: r.js('return location.pathname') == path)
        expected = preview_mode == 'valid'
        if expected:
            r.wait(lambda: r.js('return !!document.querySelector(".vsa-c")'))
        else:
            r.wait(lambda: r.js('return !!document.querySelector("[role=status]")'))
        state = r.js('''return {path:location.pathname,clean:!location.hash&&!new URL(location.href).searchParams.has('vs_anim_preview'),
openerNull:window.opener===null,rendered:!!document.querySelector('.vsa-c'),notice:!!document.querySelector('[role=status]'),
storageSame:localStorage.getItem('vsAnim')===__beforeStorage.local&&sessionStorage.getItem('vsAnimV')===__beforeStorage.session,
pageErrors:__reviewErrors.length};''')
        r.check('real_browser_popup_navigated_exact_allowed_path', state['path'] == path)
        r.check('actual_popup_noopener', state['openerNull'])
        r.check('token_and_marker_removed_from_popup_address', state['clean'])
        r.check('expected_real_preview_render', state['rendered'] == expected)
        r.check('visitor_counters_unchanged', state['storageSame'])
        r.check('popup_page_errors_zero', state['pageErrors'] == 0)
        requests = [x for x in r.f.http if x['case_id'] == cid and x['path'] == '/admin2/api/anim' and x['action'] == 'test_preview']
        r.check('real_preview_get_with_private_header', len(requests) == 1 and requests[0]['method'] == 'GET' and requests[0]['token_header_matches'])
        r.check('no_token_in_http_query_or_referrer', all(not x['query_has_fixture_token'] and not x['fixture_token_in_referrer'] for x in requests))
        r.check('single_test_link_post', r.f.count('test_link') == 1)
        r.observe(actual_popup_not_intercepted=True, destination=path, backend_auth='synthetic ' + preview_mode + '; actual PHP tested separately', raw_fragment_exported=False)
        r.driver.close(); r.driver.switch_to.window(r.main_handle)
    for index, (name, path) in enumerate([('home', '/'), ('search', '/search/'), ('account', '/account/'), ('messages', '/account/messages/')], 24):
        r.new_case('CORE' + str(index) + '_actual_popup_allowed_' + name, lambda cid, p=path: popup(cid, p))
    r.new_case('CORE28_actual_popup_synthetic_expiry_403', lambda cid: popup(cid, '/', 'expired'))
    r.new_case('CORE29_actual_popup_synthetic_role_revoked_403', lambda cid: popup(cid, '/account/', 'role_revoked'))

    def rejected(cid, build):
        r.open(cid); r.f.link_url = build(r.f.token)
        before = set(r.driver.window_handles); r.click('Показать мне')
        r.wait(lambda: r.f.count('test_link') == 1)
        # A fulfilled link HTTP response followed by two frames ensures the
        # candidate continuation ran before an absence-of-popup observation.
        r.wait(lambda: all(p.finished.is_set() for p in r.f.active_plans if p.action == 'test_link'))
        r.pause(.35)
        extra = set(r.driver.window_handles)-before
        r.check('rejected_url_did_not_open_real_window', not extra, {'new_window_count': len(extra)})
        r.check('rejected_url_did_not_navigate_preview_route', not any(x['case_id'] == cid and x['event'] == 'preview_navigation' for x in r.f.timeline))
        r.check('one_link_request_no_retry', r.f.count('test_link') == 1)
        r.observe(raw_url_exported=False, url_case=cid)
    suffix = lambda token: '?vs_anim_preview=1#vs_anim_test=' + token
    rejected_values = [
        ('absolute_https', lambda t: 'https://review.invalid/' + suffix(t)),
        ('absolute_http', lambda t: 'http://review.invalid/' + suffix(t)),
        ('scheme_relative', lambda t: '//review.invalid/' + suffix(t)),
        ('javascript_scheme', lambda t: 'javascript:document.title="fixture"'),
        ('data_scheme', lambda t: 'data:text/html,fixture'),
        ('wrong_internal_path', lambda t: '/admin2/' + suffix(t)),
        ('ad_path_not_allowlisted', lambda t: '/ad/fixture/' + suffix(t)),
        ('account_missing_slash', lambda t: '/account' + suffix(t)),
        ('extra_query_parameter', lambda t: '/?vs_anim_preview=1&extra=1#vs_anim_test=' + t),
        ('token_in_query', lambda t: '/?vs_anim_preview=1&vs_anim_test=' + t),
        ('marker_missing', lambda t: '/#vs_anim_test=' + t),
        ('marker_wrong_value', lambda t: '/?vs_anim_preview=2#vs_anim_test=' + t),
        ('key_too_short', lambda t: '/' + suffix(t[:-1])),
        ('key_too_long', lambda t: '/' + suffix(t + 'a')),
        ('key_nonhex', lambda t: '/' + suffix('G' + t[1:])),
        ('extra_fragment_parameter', lambda t: '/' + suffix(t) + '&extra=1'),
        ('encoded_path', lambda t: '/%73earch/' + suffix(t)),
        ('trailing_linefeed', lambda t: '/' + suffix(t) + '\n'),
        ('trailing_carriage_return', lambda t: '/' + suffix(t) + '\r'),
        ('non_string', lambda t: 12345),
    ]
    for index, (name, build) in enumerate(rejected_values, 30):
        r.new_case('CORE' + str(index) + '_actual_popup_reject_' + name, lambda cid, build=build: rejected(cid, build))
    r.report['extra_matrix'] = {
        'cases': 38, 'confirmation': 4, 'media': 5, 'pending_cap_link': 1,
        'late_link': 2, 'actual_allowed_popups': 4, 'synthetic_expiry_role_popups': 2,
        'rejected_url_values': 20, 'window_open_intercepted': False,
        'product_bytes_modified': False, 'mocked_fetch': False,
    }
