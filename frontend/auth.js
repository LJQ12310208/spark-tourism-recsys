// 从新闻项目 common.js 迁移弹窗、字段校验和滑块，账户由智游 Flask API 管理。
const Auth = (() => {
  const byId = id => document.getElementById(id);
  const key = "zhiyou_token";
  const api = location.origin === "http://127.0.0.1:5173" ? "http://127.0.0.1:5000/api/" : "/api/";
  let token = "";
  let busy = false;
  let modal, slider;

  function clearSession() {
    token = "";
    for (const store of ["localStorage", "sessionStorage"]) {
      try {
        window[store].removeItem(key);
        window[store].removeItem("zhiyou_live");
        window[store].removeItem("zhiyou_current_user");
      } catch { /* 浏览器可能禁用存储 */ }
    }
  }

  function logout(expired = false) {
    clearSession();
    const url = new URL(location.href);
    if (expired) url.searchParams.set("showLogin", "1");
    else url.searchParams.delete("showLogin");
    // 清空上一位用户的画像、详情、推荐缓存及待执行动作。
    history.replaceState(null, "", url);
    location.reload();
  }

  async function request(path, method = "GET", payload) {
    if (location.protocol === "file:") {
      return { code: 503, msg: "请先运行 python -m backend.app，再用浏览器打开 http://127.0.0.1:5000/。" };
    }
    const headers = { Accept: "application/json" };
    const upload = payload instanceof FormData;
    if (payload && !upload) headers["Content-Type"] = "application/json";
    const credential = path.startsWith("auth/") ? "" : token;
    if (credential) headers.Authorization = "Bearer " + credential;
    try {
      const response = await fetch(api + path, {
        method, headers, body: upload ? payload : JSON.stringify(payload), signal: AbortSignal.timeout(upload ? 60000 : 15000)
      });
      const result = await response.json();
      if (response.status === 401 && credential && credential === token) logout(true);
      return result;
    } catch {
      return { code: 503, msg: "无法连接智游后端，请检查服务后重试。" };
    }
  }

  async function restore() {
    let saved;
    try { saved = sessionStorage.getItem(key) || localStorage.getItem(key); } catch {}
    // 上一版本的 MySQL 预览页把 token 放在用户对象中。只取 token，重新查本人画像。
    if (!saved) {
      try { saved = JSON.parse(sessionStorage.getItem("zhiyou_live"))?.token; } catch {}
    }
    if (!saved) return;
    token = saved;
    const res = await request("user/profile");
    if (res.code === 200) {
      APP_STATE.user = res.data;
      return res;
    } else {
      token = "";
      if (res.code !== 401) showToast(res.msg, "warn");
    }
  }

  function field(id, label, placeholder, autocomplete) {
    const secret = autocomplete !== "username";
    return `<div class="field">
      <label for="${id}">${label}</label>
      <input id="${id}" name="${id}" type="${secret ? "password" : "text"}"
        class="${secret ? "secret" : ""}" required autocomplete="${autocomplete}"
        placeholder="${placeholder}" aria-describedby="${id}Error">
      ${secret ? `<button type="button" class="reveal" aria-controls="${id}" aria-pressed="false">显示</button>` : ""}
      <div class="error" id="${id}Error" aria-live="polite"></div>
    </div>`;
  }

  function markup(demo) {
    return `<dialog id="authModal" aria-labelledby="authModalTitle" aria-describedby="authPromptReason">
      <div class="intro">
        <button id="btnCloseAuthModal" type="button" aria-label="关闭">×</button>
        <h2 id="authModalTitle">登录智游中国</h2>
        <p id="authPromptReason"></p>
      </div>
      <div class="tabs">
        <button id="tabLogin" type="button">账号登录</button>
        <button id="tabRegister" type="button">新用户注册</button>
      </div>
      <form id="loginForm" novalidate>
        ${field("loginUsername", "用户名", "输入已注册的用户名", "username")}
        ${field("loginPassword", "密码", "输入密码", "current-password")}
        <label class="remember"><input type="checkbox" id="rememberMe">在此设备记住我（最长 24 小时）</label>
        <div id="loginSlider">
          <div class="slider-track"></div><span class="slider-text" aria-live="polite"></span>
          <button class="thumb" type="button" aria-label="向右拖动滑块，或按回车键完成验证"></button>
        </div>
        <div id="loginError" class="error" role="alert"></div>
        <button type="submit">立即登录</button>
        <div class="presets">${demo ? "填入演示账号" : "按兴趣注册"}
          <button id="btnDemoUser1" type="button">${demo ? "demo1" : "自然探索"}</button>
          <button id="btnDemoUser2" type="button">${demo ? "demo2" : "人文之旅"}</button>
          ${demo ? '<button type="button" data-preset="demo_admin">管理员</button>' : ''}
          ${demo && location.pathname === '/spot-studio' ? '<button type="button" data-preset="demo_review">景点复审员</button>' : ''}
        </div>
      </form>
      <form id="registerForm" novalidate>
        ${field("regUsername", "用户名", "3～32 个字符", "username")}
        ${field("regPassword", "密码", "至少 6 个字符", "new-password")}
        ${field("regConfirmPassword", "确认密码", "请再次输入密码", "new-password")}
        <span id="regTagCount"></span>选择 2～3 个兴趣标签
        <div id="regTagGrid"></div>
        <div id="registerError" class="error" role="alert"></div>
        <button type="submit">注册并进入地图</button>
      </form>
    </dialog>`;
  }

  // 这是原项目的前端交互验证。真正的身份校验在服务端完成。
  function initSlider(box) {
    const thumb = box.querySelector(".thumb");
    const track = box.querySelector(".slider-track");
    const label = box.querySelector(".slider-text");
    let pointer, startX;
    const maxDrag = () => box.clientWidth - thumb.offsetWidth - 6;
    function reset() {
      pointer = null;
      box.classList.remove("success");
      thumb.style.transform = "translateX(0)";
      thumb.textContent = "→";
      track.style.width = "0";
      label.textContent = "向右拖动滑块完成验证";
    }
    function complete() {
      pointer = null;
      box.classList.add("success");
      thumb.style.transform = "translateX(" + maxDrag() + "px)";
      thumb.textContent = "✓";
      track.style.width = "100%";
      label.textContent = "验证通过";
      byId("loginError").textContent = "";
    }
    thumb.onpointerdown = e => {
      if (!e.isPrimary || e.button !== 0 || box.classList.contains("success")) return;
      pointer = e.pointerId;
      startX = e.clientX;
      thumb.setPointerCapture(pointer);
    };
    thumb.onpointermove = e => {
      if (pointer !== e.pointerId) return;
      const distance = Math.max(0, e.clientX - startX);
      if (distance >= maxDrag() * 0.9) return complete();
      thumb.style.transform = "translateX(" + distance + "px)";
      track.style.width = distance + "px";
    };
    thumb.onlostpointercapture = e => { if (pointer === e.pointerId) reset(); };
    thumb.onclick = e => { if (e.detail === 0) complete(); };
    new ResizeObserver(() => {
      if (box.clientWidth && box.classList.contains("success")) complete();
    }).observe(box);
    return {reset, passed: () => box.classList.contains("success")};
  }

  function fieldError(input, msg) {
    input.setAttribute("aria-invalid", Boolean(msg));
    byId(input.id + "Error").textContent = msg;
    return !msg;
  }

  function validate(input) {
    const user = input.autocomplete === "username";
    const value = user ? input.value.trim() : input.value;
    const len = Array.from(value).length;
    let msg = "";
    if (!value) msg = user ? "请输入用户名" : "请输入密码";
    else if (user && (len < 3 || len > 32)) msg = "用户名长度应为 3～32 个字符";
    else if (!user && (len < 6 || len > 256)) msg = "密码长度应为 6～256 个字符";
    else if (input.id === "regConfirmPassword" && value !== byId("regPassword").value) msg = "两次输入的密码不一致";
    return fieldError(input, msg);
  }

  function reveal(btn, visible) {
    byId(btn.getAttribute("aria-controls")).type = visible ? "text" : "password";
    btn.textContent = visible ? "隐藏" : "显示";
    btn.setAttribute("aria-pressed", visible);
  }

  function selectMode(register) {
    byId("tabLogin").setAttribute("aria-pressed", !register);
    byId("tabRegister").setAttribute("aria-pressed", register);
    byId("loginForm").hidden = register;
    byId("registerForm").hidden = !register;
    byId("authModalTitle").textContent = register ? "创建智游账号" : "登录智游中国";
    byId("loginError").textContent = byId("registerError").textContent = "";
    modal.querySelectorAll(".reveal").forEach(btn => reveal(btn, false));
    modal.querySelectorAll(".field input").forEach(input => fieldError(input, ""));
    slider.reset();
    if (register) renderSelectableTagGrid("regTagGrid", APP_STATE.regSelectedTags, "regTagCount");
    byId(register ? "regUsername" : "loginUsername").focus();
  }

  function open(reason) {
    byId("authPromptReason").textContent = reason || "登录后即可查看个性化景点推荐。";
    modal.showModal();
    selectMode(false);
  }

  function close() {
    if (busy) return;
    modal.close();
    APP_STATE.pendingAction = null;
    modal.querySelectorAll("form").forEach(form => form.reset());
    slider.reset();
  }

  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const register = form.id === "registerForm";
    const error = byId(register ? "registerError" : "loginError");
    error.textContent = "";
    const invalid = [...form.querySelectorAll(".field input")].filter(input => !validate(input));
    if (invalid.length) return invalid[0].focus();
    if (!register && !slider.passed()) {
      error.textContent = "请先完成滑块验证";
      return;
    }
    const tags = APP_STATE.regSelectedTags;
    if (register && (tags.length < 2 || tags.length > 3)) {
      error.textContent = "请选择 2～3 个不同的兴趣标签";
      return;
    }
    const payload = {
      username: byId(register ? "regUsername" : "loginUsername").value.trim(),
      password: byId(register ? "regPassword" : "loginPassword").value
    };
    if (register) payload.prefer_tags = tags;
    const button = form.querySelector("[type=submit]");
    const original = button.textContent;
    busy = true;
    button.textContent = register ? "注册中…" : "登录中…";
    modal.querySelectorAll("button,input").forEach(el => el.disabled = true);
    const res = await request(register ? "auth/register" : "auth/login", "POST", payload);
    modal.querySelectorAll("button,input").forEach(el => el.disabled = false);
    button.textContent = original;
    busy = false;
    if (res.code !== 200 || !res.data?.token) {
      slider.reset();
      error.textContent = res.msg || "请求失败，请重试";
      return;
    }
    clearSession();
    const {token: issued, ...user} = res.data;
    token = issued;
    try {
      const store = !register && byId("rememberMe").checked ? localStorage : sessionStorage;
      store.setItem(key, token);
    } catch { showToast("浏览器禁止存储，刷新后需要重新登录", "warn"); }
    const pending = APP_STATE.pendingAction;
    close();
    APP_STATE.user = user;
    showToast((register ? "注册成功，欢迎 " : "欢迎回来，") + user.username, "success");
    await refreshUserWeightsAndUI();
    if (APP_STATE.user === user && pending) await pending();
  }

  function bind(demo) {
    document.body.insertAdjacentHTML("beforeend", markup(demo));
    modal = byId("authModal");
    slider = initSlider(byId("loginSlider"));
    byId("tabLogin").onclick = () => selectMode(false);
    byId("tabRegister").onclick = () => selectMode(true);
    byId("btnCloseAuthModal").onclick = close;
    modal.oncancel = e => { e.preventDefault(); close(); };
    modal.onclick = e => { if (e.target === modal) close(); };
    modal.querySelectorAll(".field input").forEach(input => {
      input.onblur = () => validate(input);
      input.oninput = () => {
        fieldError(input, "");
        input.form.querySelector("[role=alert]").textContent = "";
      };
    });
    modal.querySelectorAll(".reveal").forEach(btn => {
      btn.onclick = () => reveal(btn, btn.getAttribute("aria-pressed") !== "true");
    });
    for (const n of [1, 2]) {
      byId("btnDemoUser" + n).onclick = () => {
        if (demo) {
          selectMode(false);
          byId("loginUsername").value = "demo" + n;
          byId("loginPassword").value = "123456";
        } else {
          APP_STATE.regSelectedTags = n === 1 ? ["自然风光", "休闲度假"] : ["历史古迹", "博物展览"];
          selectMode(true);
        }
      };
    }
    byId("loginForm").onsubmit = byId("registerForm").onsubmit = submit;
    modal.querySelectorAll("[data-preset]").forEach(btn => {
      btn.onclick = () => {
        selectMode(false);
        byId("loginUsername").value = btn.dataset.preset;
        byId("loginPassword").value = "123456";
      };
    });
    byId("btnLogout").onclick = () => logout();
    window.addEventListener("storage", event => {
      // 另一个标签页已退出或切换了同一份长期登录凭证。
      if (event.key === key && token && event.oldValue === token) location.reload();
    });
    if (!APP_STATE.user && new URLSearchParams(location.search).get("showLogin") === "1") open();
  }

  return { bind, open, restore, request };
})();
