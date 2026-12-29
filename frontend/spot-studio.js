const $ = id => document.getElementById(id);
const APP_STATE = {user:null, regSelectedTags:[], pendingAction:null};
const editor = $('editor'), fields = editor.elements;
const statusNames = {pending:'待审核', approved:'已上架', rejected:'已退回'};
const endpoint = 'spot-submissions';
let tags = [], selected = [], isAdmin = false, tab = 'new', page = 1, version = 0;
let photoUrl, reviewing, decision;

function showToast(text, type) {
  $('message').textContent = text;
  $('message').className = type === 'warn' ? 'error' : '';
  $('message').hidden = !text;
}

function tagButtons(node, values, max, update) {
  node.replaceChildren();
  for (const tag of tags) {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = tag;
    const paint = () => {
      button.className = 'tag-pill' + (values.includes(tag) ? ' selected' : '');
      button.setAttribute('aria-pressed', String(values.includes(tag)));
    };
    button.onclick = () => {
      if (values.includes(tag)) values.splice(values.indexOf(tag), 1);
      else if (values.length < max) values.push(tag);
      else return update('最多选择 ' + max + ' 个标签');
      paint();
      update('');
    };
    paint();
    node.append(button);
  }
}

function renderSelectableTagGrid(id, values, count) {
  const update = error => {
    $(count).textContent = '已选 ' + values.length + ' / 3';
    $('registerError').textContent = error;
  };
  tagButtons($(id), values, 3, update);
  update('');
}

function priceText(value) {
  return value === null || value === '' ? '票价待查' : Number(value) === 0 ? '免费' : '¥' + value;
}

function preview() {
  $('name').textContent = fields.spot_name.value.trim() || '景点名称';
  $('location').textContent = (fields.province.value || '省份') + ' · ' + (fields.city.value.trim() || '城市');
  $('summary').textContent = selected.join(' · ') || '选择标签后在这里预览';
  $('price').textContent = priceText(fields.price.value);
  $('length').textContent = fields.intro.value.length + ' / 1000';
}

function updatePhoto() {
  if (photoUrl) URL.revokeObjectURL(photoUrl);
  const file = $('photo').files[0];
  const invalid = file && (file.size > 5*1024*1024 || !['image/jpeg','image/png','image/webp'].includes(file.type));
  $('error').textContent = invalid ? '请选择 5 MB 以内的 JPG、PNG 或 WebP 照片。' : '';
  if (invalid) $('photo').value = '';
  photoUrl = file && !invalid ? URL.createObjectURL(file) : null;
  $('cover').src = photoUrl || '/landscape.jpg';
  $('remove').hidden = !photoUrl;
  $('sample').hidden = !!photoUrl;
}

function fillForm(item) {
  editor.reset();
  updatePhoto();
  selected = item ? [...item.tags] : [];
  if (item) {
    for (const key of ['spot_name','city','address','intro','price']) fields[key].value = item[key] ?? '';
    const province = [...fields.province.options].find(o => o.value === item.province || o.text === item.province);
    fields.province.value = province?.value || '';
  }
  tagButtons($('tags'), selected, 2, msg => {
    $('error').textContent = msg;
    preview();
  });
  preview();
}

function requestLogin(action) {
  APP_STATE.pendingAction = action;
  Auth.open('普通用户可投稿，管理员登录后可审核景点。');
}

async function refreshUserWeightsAndUI() {
  $('account').textContent = APP_STATE.user?.username || '登录 / 注册';
  $('btnLogout').hidden = !APP_STATE.user;
  $('account').disabled = !!APP_STATE.user;
  if (!APP_STATE.user) return;
  isAdmin = !!APP_STATE.user.spot_admin;
  $('reviewTab').hidden = !isAdmin;
  for (const button of document.querySelectorAll('[data-tab="new"],[data-tab="mine"]')) button.hidden = isAdmin;
  if (isAdmin) {
    APP_STATE.pendingAction = null;
    await switchTab('review');
  }
}

async function switchTab(key) {
  if (key !== 'new' && !APP_STATE.user) return requestLogin(() => switchTab(key));
  tab = isAdmin ? 'review' : key === 'review' ? 'mine' : key;
  version++;
  showToast('');
  for (const button of document.querySelectorAll('[data-tab]')) {
    if (button.dataset.tab === tab) button.setAttribute('aria-current', 'page');
    else button.removeAttribute('aria-current');
  }
  $('editor').hidden = tab !== 'new';
  $('records').hidden = tab === 'new';
  $('filter').hidden = tab !== 'review';
  $('heading').textContent = tab === 'review' ? '景点审核' : '我的投稿';
  history.replaceState(null, '', tab === 'new' ? '/spot-studio' : '/spot-studio?tab=' + tab);
  if (tab !== 'new') await loadPage(1);
}

async function submit(event) {
  event.preventDefault();
  if (isAdmin) return switchTab('review');
  if (!selected.length) {
    $('error').textContent = '请至少选择一个景点标签。';
    return $('tags').querySelector('button').focus();
  }
  if (!APP_STATE.user) return requestLogin(() => {
    if (isAdmin) return;
    showToast('已登录，请确认景点资料后提交。');
    $('submit').focus();
  });
  const spot = Object.fromEntries(new FormData(editor));
  spot.tags = selected;
  if (spot.price === '') spot.price = null;
  const data = new FormData();
  data.set('spot', JSON.stringify(spot));
  if ($('photo').files.length) data.set('photo', $('photo').files[0]);
  $('submit').disabled = true;
  $('submit').textContent = '正在提交…';
  const res = await Auth.request(endpoint, 'POST', data);
  $('submit').disabled = false;
  $('submit').textContent = '提交审核';
  if (res.code !== 200) return $('error').textContent = res.msg;
  fillForm();
  await switchTab('mine');
  showToast('投稿已提交，审核通过后将自动上架。');
  window.scrollTo(0, 0);
}

function review(item, action) {
  reviewing = item;
  decision = action;
  const reject = action === 'reject';
  $('decisionTitle').textContent = (reject ? '退回' : '通过并上架') + '「' + item.spot_name + '」';
  $('reason').textContent = reject ? '请说明需要补充或修改的内容。' : '确认后，所有用户都可以查看这个景点。';
  $('reviewForm').reset();
  $('reviewForm').elements.remark.required = reject;
  $('reviewForm').elements.remark.placeholder = reject ? '必填，最多 300 字' : '选填';
  $('reviewError').textContent = '';
  $('confirm').textContent = reject ? '确认退回' : '确认上架';
  $('decision').showModal();
}

async function confirmReview(event) {
  event.preventDefault();
  const remark = $('reviewForm').elements.remark.value.trim();
  if (decision === 'reject' && !remark) return $('reviewError').textContent = '请填写退回原因。';
  $('confirm').disabled = $('cancel').disabled = true;
  const res = await Auth.request(endpoint + '/' + reviewing.id + '/review', 'POST', {decision, remark});
  $('confirm').disabled = $('cancel').disabled = false;
  if (res.code !== 200) return $('reviewError').textContent = res.msg;
  $('decision').close();
  await loadPage(page);
  showToast(decision === 'approve' ? '已上架，可在“已上架”中查看景点。' : '已退回，投稿人可查看原因。');
}

function entry(item) {
  const node = $('entry').content.firstElementChild.cloneNode(true);
  const el = selector => node.querySelector(selector);
  node.dataset.status = item.status;
  el('.badge').textContent = statusNames[item.status];
  el('small').textContent = item.username + ' · ' + item.created;
  el('h2').textContent = item.spot_name;
  el('.meta').textContent = [item.province, item.city, ...item.tags, priceText(item.price)].join(' · ');
  el('.address').textContent = item.address;
  el('.description').textContent = item.intro;
  if (item.remark) {
    el('.remark').textContent = (item.status === 'rejected' ? '退回原因　' : '审核意见　') + item.remark;
    el('.remark').hidden = false;
  }
  const actions = el('.actions');
  function button(label, fn, primary = false) {
    const btn = document.createElement('button');
    btn.textContent = label;
    btn.onclick = fn;
    if (primary) btn.className = 'primary';
    actions.append(btn);
    return btn;
  }
  if (item.has_photo) {
    const image = el('img');
    const toggle = button('查看照片', async () => {
      if (!image.src) {
        toggle.disabled = true;
        const res = await Auth.request(endpoint + '/' + item.id + '/preview');
        toggle.disabled = false;
        if (res.code !== 200) return showToast(res.msg, 'warn');
        image.src = 'data:image/jpeg;base64,' + res.data;
      }
      image.hidden = !image.hidden;
      toggle.textContent = image.hidden ? '查看照片' : '收起照片';
    });
  }
  if (item.status === 'approved') {
    const link = document.createElement('a');
    link.href = '/?spot=' + item.spot_id;
    link.textContent = '查看已上架景点 →';
    actions.append(link);
  } else if (item.status === 'rejected' && item.mine && !isAdmin) {
    button('修改后重投', () => {
      fillForm(item);
      switchTab('new');
      showToast('已带入原稿，请修改后重新提交。' + (item.has_photo ? '封面照片需要重新选择。' : ''));
      window.scrollTo(0, 0);
    });
  } else if (item.status === 'pending' && isAdmin) {
    if (item.mine) actions.append('请等待另一位管理员审核。');
    else if (tab === 'review') {
      button('通过并上架', () => review(item, 'approve'), true);
      button('退回修改', () => review(item, 'reject'));
    }
  }
  return node;
}

async function loadPage(n) {
  const seq = ++version;
  const scope = tab === 'review' ? $('filter').value : 'mine';
  $('list').textContent = '正在读取投稿…';
  $('page').parentElement.hidden = true;
  const res = await Auth.request(endpoint + '?scope=' + scope + '&page=' + n);
  if (seq !== version) return;
  const list = $('list');
  if (res.code !== 200) return list.textContent = res.msg;
  if (n > 1 && !res.data.items.length) return loadPage(n - 1);
  page = n;
  list.replaceChildren(...res.data.items.map(entry));
  if (!res.data.items.length) {
    const empty = document.createElement('p');
    empty.className = 'sheet';
    empty.textContent = tab === 'review' ? '当前没有' + statusNames[scope] + '的景点。' : '你还没有投稿。选择“新增景点”分享第一个地方吧。';
    list.append(empty);
  }
  $('prev').disabled = page === 1;
  $('next').disabled = !res.data.more;
  $('page').textContent = '第 ' + page + ' 页';
  $('page').parentElement.hidden = page === 1 && !res.data.more;
}

async function init() {
  const [health, options] = await Promise.all([Auth.request('health'), Auth.request(endpoint + '/options')]);
  if (options.code !== 200) return showToast(options.msg, 'warn');
  tags = options.data.tags;
  for (const [key, name] of Object.entries(options.data.provinces)) fields.province.add(new Option(name, key));
  fillForm();
  await Auth.restore();
  Auth.bind(health.data?.mode === 'mock');
  $('account').onclick = () => requestLogin(null);
  for (const btn of document.querySelectorAll('[data-tab]')) btn.onclick = () => switchTab(btn.dataset.tab);
  editor.oninput = preview;
  editor.onsubmit = submit;
  $('photo').onchange = updatePhoto;
  $('remove').onclick = () => { $('photo').value = ''; updatePhoto(); };
  $('refresh').onclick = () => loadPage(page);
  $('prev').onclick = () => loadPage(page - 1);
  $('next').onclick = () => loadPage(page + 1);
  $('filter').onchange = () => loadPage(1);
  $('reviewForm').onsubmit = confirmReview;
  $('cancel').onclick = () => $('decision').close();
  $('decision').oncancel = e => { if ($('confirm').disabled) e.preventDefault(); };
  $('submit').disabled = false;
  await refreshUserWeightsAndUI();
  const key = new URLSearchParams(location.search).get('tab');
  if (!isAdmin && ['mine','review'].includes(key)) await switchTab(key);
}
init().catch(() => showToast('加载失败，请刷新后重试。', 'warn'));
