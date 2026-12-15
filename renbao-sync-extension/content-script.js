(function () {
  const isRenbao = location.hostname === "luna.compal-health.com";

  function clean(value) {
    return String(value || "").replace(/\s+/g, " ").trim();
  }

  function normalizeHeader(value) {
    return clean(value).replace(/[：:（）()\[\]【】]/g, "").toLowerCase();
  }

  const aliases = {
    source_id: ["來源編號", "仁寶編號", "個案編號", "個案id", "caseid", "employeeid", "id"],
    case_no: ["案號", "個案案號", "case no", "caseno"],
    code: ["員工編號", "員工代號", "工號", "employee code", "employeecode"],
    name: ["姓名", "個案姓名", "員工姓名", "name"],
    id_no: ["身分證字號", "身份證字號", "idno", "身分證"],
    gender: ["性別", "gender"],
    phone: ["電話", "手機號碼", "手機", "聯絡電話", "phone"],
    cms_level: ["cms等級", "cms級別", "照顧等級", "cmslevel"],
    main_supervisor: ["主責督導", "督導員", "督導", "主要督導", "supervisor"],
    service_start: ["服務開始日", "服務開始日期", "服務起日", "服務開始", "servicestart"],
    status: ["狀態", "服務狀態", "status"],
    city: ["居住縣市", "縣市", "city"],
    district: ["鄉鎮區", "居住區域", "鄉鎮市區", "區域", "district"],
    role: ["角色", "職稱"],
    deputy_supervisor: ["副督導"],
    birth_date: ["生日", "出生日期"],
    category: ["分類"],
    hire_date: ["到職日"],
    leave_date: ["離職日"],
    ministry_case_no: ["衛福案號"],
    welfare_type: ["福利身份別", "福利身分別", "身分別"],
    village: ["里別", "村里"],
    source: ["來源"],
    payment_basis: ["支付基準"],
    service_end: ["服務結束日", "服務結束日期"],
    address: ["地址", "居住地址", "address"]
  };

  function fieldName(header) {
    const normalized = normalizeHeader(header);
    for (const [field, candidates] of Object.entries(aliases)) {
      if (candidates.some((candidate) => normalized === normalizeHeader(candidate))) return field;
    }
    return "";
  }

  function sourceFromRow(row, values) {
    const direct = row.getAttribute("data-id") || row.getAttribute("data-case-id") || row.dataset.sourceId;
    if (direct) return clean(direct);
    for (const link of row.querySelectorAll('a[href]')) {
      const match = link.pathname.match(/^\/(?:employee|case|client|staff)\/([a-z0-9_-]+)\/?$/i);
      if (match) return match[1];
    }
    return values.code || values.case_no || "";
  }

  function extractTableRecords() {
    const employeePage = /employee|staff/i.test(location.pathname);
    const results = [];
    for (const table of document.querySelectorAll("table")) {
      if (!table.getClientRects().length) continue;
      const headerCells = table.querySelectorAll("thead th").length
        ? Array.from(table.querySelectorAll("thead th"))
        : Array.from(table.querySelectorAll("tr:first-child th, tr:first-child td"));
      const headers = headerCells.map(cell => {
        const copy = cell.cloneNode(true);
        copy.querySelectorAll('input,select,svg,.select2,.ui-select-container,.sr-only,.visually-hidden,[aria-hidden=true]').forEach(n => n.remove());
        return clean(copy.textContent).split(/Filter by/i)[0].replace(/[↑↓▲▼▾▴]/g, "");
      });
      if (!headers.length || !headers.some((header) => fieldName(header) === "name")) continue;
      if (!headers.some(h => fieldName(h) === (employeePage ? "code" : "case_no"))) continue;
      const rows = table.querySelectorAll("tbody tr").length ? table.querySelectorAll("tbody tr") : table.querySelectorAll("tr");
      for (const row of rows) {
        if (!row.getClientRects().length) continue;
        const cells = Array.from(row.cells);
        if (!cells.length) continue;
        const values = {};
        headers.forEach((header, index) => {
          const field = fieldName(header);
          if (!field || !cells[index]) return;
          const value = clean(cells[index].innerText || cells[index].textContent);
          if (value && !/^(?:[-—]+|無|未設定)$/.test(value) && !/[*＊●]/.test(value)) values[field] = value;
        });
        if (!values.name) continue;
        values.entity_type = employeePage ? "employee" : "client";
        if (employeePage) values.supervisor = values.main_supervisor;
        values.source_id = values.source_id || sourceFromRow(row, values);
        if (!values.source_id) continue;
        results.push(values);
      }
    }
    return results;
  }

  function basicRecord() {
    const match = location.pathname.match(/^\/(case|employee)\/([a-f0-9]{24})\/?$/i);
    if (!match || !isRenbao) return [];
    const staff = match[1] === "employee";
    const values = {source_id: match[2], entity_type: staff ? "employee" : "client"};
    const extra = staff ? {"電子信箱":"email","住家電話":"home_phone","國籍":"nationality","每週最大工時":"weekly_hours","職務類別":"job_type"}
      : {"身高":"height","體重":"weight","小腿圍":"calf_size","教育程度":"education","疾病史":"disease_history"};
    const allowed = staff ? ["code","name","id_no","phone","gender","birth_date","hire_date","category"]
      : ["case_no","ministry_case_no","name","id_no","phone","gender","birth_date","category","source"];
    const seen = new Set();
    for (const group of document.querySelectorAll(".form-group")) {
      if (!group.getClientRects().length) continue;
      const title = clean(group.firstElementChild?.textContent).replace(/[*＊：:\s]/g,"");
      if (!staff && /^(主要聯絡人|聯絡人|主要照顧者)/.test(title)) break;
      if (staff && /^(帳號|中央系統帳號)/.test(title)) continue;
      const key = fieldName(title);
      const field = Object.hasOwn(extra,title) ? extra[title] : allowed.includes(key) ? key : "";
      if (!field || seen.has(field)) continue;
      seen.add(field);
      const control = group.querySelector("select,textarea,input:not([type=hidden]):not([type=password]):not([type=checkbox]):not([type=radio])");
      if (!control || control.closest(".Select-input") || (!control.readOnly && !control.disabled)) continue;
      const value = clean(control.selectedOptions?.[0]?.textContent || control.value);
      if (value && !/[*＊●]|^(-+|請選擇|未設定)$/.test(value)) values[field] = value;
    }
    return values.name && values[staff ? "code":"case_no"] ? [values] : [];
  }

  function detailRecords() {
    const match = location.pathname.match(/^\/(case|employee)\/(certification|footprintRecord|bodyMeasure|hcPersonalizedServiceTime|toccRecord)\/([a-f0-9]{24})\/?$/i);
    if (!match) return [];
    const staff = match[1] === "employee";
    const specs = {
      certification:["certificate",10,1,"證書 / 證照名稱",[1,2,3,4,5,6,7,8]],
      footprintRecord:["footprint",3,1,"足跡",[0,1]],
      bodyMeasure:["measure",4,1,"量測類別",[0,1,2]],
      hcPersonalizedServiceTime:["serviceTime",7,4,"個人化時間(分)",[1,4,5,6]],
      toccRecord:["tocc",staff?13:12,1,staff?"問卷日期":"排班日期",Array.from({length:staff?12:11},(_,i)=>i)]
    };
    const [kind,len,col,label,indices] = specs[match[2]];
    const result = [];
    for (const table of document.querySelectorAll("table")) {
      if (!table.getClientRects().length) continue;
      const headers = [...table.querySelectorAll("thead th")];
      if (headers.length !== len || clean(headers[col].innerText.split("\n")[0])!==label) continue;
      for (const tr of table.querySelectorAll("tbody tr")) {
        if (!tr.getClientRects().length || tr.cells.length !== len) continue;
        const cells = indices.map(index=>{
          const cell = tr.cells[index], input = cell.querySelector("input,textarea,select");
          if (!input) return clean(cell.innerText);
          if (!input.disabled && !input.readOnly) throw Error("editing");
          return input.type==="checkbox" ? (input.checked?"是":"否") : clean(input.value);
        });
        if (!cells[0] || cells.some(v=>/[*＊●]{2,}/.test(v))) throw Error("masked");
        if (kind==="serviceTime" && !cells[1]) continue;
        result.push({entity_type:staff?"employee":"client",source_id:match[3],detail_rows:[{kind,cells}]});
      }
    }
    return result;
  }

  function extractRecords() {
    if (isRenbao && /^\/(case|employee)\/[^/]+\/[a-f0-9]{24}\/?$/i.test(location.pathname)) return detailRecords();
    if (!isRenbao || !/^\/(case|client|employee|staff)\/?$/i.test(location.pathname)) return [];
    return extractTableRecords();
  }

  async function collectPages() {
    const pager = () => Array.from(document.querySelectorAll(".pagination.react-bootstrap-table-page-btns-ul"))
      .filter(node => node.getClientRects().length);
    const number = () => Number(pager()[0]?.querySelector("li.active")?.innerText);
    const control = label => Array.from(pager()[0]?.querySelectorAll("li:not(.disabled) a") || [])
      .find(a => a.innerText.trim() === label && a.getAttribute("aria-disabled") !== "true");
    const fingerprint = () => JSON.stringify(extractRecords().map(r=>r.detail_rows || r.source_id));
    const fail = () => { throw Error("翻頁未完成，未送出資料。請保持列表開啟並重新同步。"); };
    if (!pager().length) return extractRecords();
    if (pager().length !== 1 || !number()) fail();
    const original = number();
    const move = async (button, target) => {
      const previous = fingerprint();
      button.click();
      for (let i=0; i<40; i++) {
        await new Promise(resolve => setTimeout(resolve,150));
        const current = fingerprint();
        if (number() === target && current !== "[]" && current !== previous) return;
      }
      fail();
    };
    const result = [];
    try {
      if (original !== 1) {
        const first = control("<<") || control("1");
        if (!first) fail();
        await move(first,1);
      }
      for (let page=1; page<=500; page++) {
        const rows = extractRecords();
        if (!rows.length || number() !== page) fail();
        result.push(...rows);
        const next = control(">");
        if (!next) {
          if (control(">>") || control(String(page+1))) fail();
          return result;
        }
        await move(next,page+1);
      }
      fail();
    } finally {
      if (number() && number() !== original) {
        const direct = control(String(original));
        if (direct) await move(direct,original);
        else if (control("<<")) {
          await move(control("<<"),1);
          for (let i=2;i<=original;i++) {
            const next = control(">");
            if (!next) fail();
            await move(next,i);
          }
        }
      }
    }
  }

  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (message?.type === "ICARE_READY") {
      sendResponse({ok: !isRenbao && Boolean(document.querySelector('#renbao-sync-trigger'))});
      return false;
    }
    if (message && message.type === "SYNC_RECORDS" && !isRenbao) {
      const token = document.querySelector('meta[name="csrf-token"]')?.content || "";
      fetch("/sync/renbao/import", {
        method: "POST",
        credentials: "same-origin",
        headers: {"Content-Type": "application/json", "X-CSRF-Token": token},
        body: JSON.stringify({records: message.records || [], source_url: message.sourceUrl || ""})
      }).then(async (response) => {
        const data = await response.json().catch(() => ({ok: false, message: `同步回應錯誤（${response.status}）。`}));
        sendResponse(data);
      }).catch((error) => sendResponse({ok: false, message: error.message || "無法連線到 i 照護。"}));
      return true;
    }
    if (message && message.type === "EXTRACT_RENBAO") {
      if (isRenbao && message.allPages) {
        (/^\/(case|employee)\/[a-f0-9]{24}\/?$/i.test(location.pathname) ? Promise.resolve(basicRecord()) : collectPages()).then(records=>sendResponse({ok:true,records}))
          .catch(()=>sendResponse({ok:false,message:"無法完整讀取分頁，已取消同步。請確認仁寶列表已載入。"}));
      } else sendResponse({ok: isRenbao, records: isRenbao ? (/^\/(case|employee|client|staff)\/?$/i.test(location.pathname) ? extractRecords() : []) : []});
      return true;
    }
    if (message && message.type === "PING") {
      sendResponse({ok: true, isRenbao});
      return true;
    }
    return false;
  });

  if (!isRenbao) {
    document.querySelectorAll("#renbao-sync-trigger, #renbao-sync-large-trigger").forEach(trigger => {
      trigger.addEventListener("click", event => {
        event.preventDefault();
        if (trigger.hasAttribute("aria-busy")) return;
        const target = document.getElementById("renbao-sync-large-trigger") ? location.pathname : trigger.href;
        trigger.setAttribute("aria-busy", "true");
        const original = trigger.innerHTML;
        trigger.textContent = "同步中…";
        chrome.runtime.sendMessage({type:"SYNC_NOW"}, result => {
          trigger.removeAttribute("aria-busy");
          trigger.innerHTML = original;
          if (chrome.runtime.lastError || !result?.ok) {
            alert(result?.message || "同步未完成，請重新整理仁寶與 i 照護頁面。");
            return;
          }
          location.href = target;
        });
      });
    });
    document.querySelector('#sync-install')?.removeAttribute('open');
  }
})();
