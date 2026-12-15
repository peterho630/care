// Docker/NAS default. Users can change this in the popup for a different
// NAS address, QuickConnect HTTPS URL, or local development port.
const DEFAULT_ICARE_URL = "http://localhost:18000";
const ALARM_NAME = "renbao-auto-sync";

async function settings() {
  return chrome.storage.local.get({icareUrl: DEFAULT_ICARE_URL, autoSync: true, intervalMinutes: 15, lastResult: null});
}

function normalizeBaseUrl(value) {
  try {
    const url = new URL(value || DEFAULT_ICARE_URL);
    if (['localhost','127.0.0.1','localhost','care.example.invalid'].includes(url.hostname) &&
        ['http:','https:'].includes(url.protocol)) return url.origin;
  } catch {}
  return '';
}

async function targetTab(origin) {
  for (const tab of await chrome.tabs.query({})) {
    if (!origin || !tab.url?.startsWith(origin + '/')) continue;
    try {
      if ((await chrome.tabs.sendMessage(tab.id, {type:'ICARE_READY'}))?.ok) return tab;
    } catch {}
  }
  return null;
}

async function extract(tabId, allPages) {
  try {
    return await chrome.tabs.sendMessage(tabId, {type: "EXTRACT_RENBAO", allPages});
  } catch (_error) {
    return null;
  }
}

let running;
let fullRun = false;
function syncOnce(allPages=false) {
  if (running && allPages && !fullRun) return running.then(()=>syncOnce(true));
  if (!running) fullRun = allPages;
  if (!running) running = runSync(allPages).finally(() => { running = null; });
  return running;
}

async function runSync(allPages) {
  const renbaoTabs = (await chrome.tabs.query({})).filter((tab) =>
    tab.url && tab.url.startsWith("https://luna.compal-health.com/") && (/^\/(case|client|employee|staff)\/?$/i.test(new URL(tab.url).pathname) || (allPages && /^\/(case|employee)\/(?:(?:certification|footprintRecord|bodyMeasure|hcPersonalizedServiceTime|toccRecord)\/)?[a-f0-9]{24}\/?$/i.test(new URL(tab.url).pathname)))
  );
  if (!renbaoTabs.length) return {ok: false, message: "找不到已開啟的仁寶個案或員工列表。"};
  const records = [];
  for (const tab of renbaoTabs) {
    const extracted = await extract(tab.id, allPages);
    if (!extracted || extracted.ok === false) return {ok:false,message:extracted?.message || "請重新整理仁寶列表後再試。"};
    if (extracted?.records?.length) records.push(...extracted.records);
  }
  const unique = new Map(), details = new Map();
  for (const record of records) {
    const key = `${record.entity_type || "client"}:${record.source_id || record.case_no || record.id_no || record.name}`;
    if (record.detail_rows) {
      const group = details.get(key) || {...record, detail_rows:[]};
      group.detail_rows.push(...record.detail_rows);
      details.set(key,group);
      continue;
    }
    const prior = unique.get(key);
    if (prior && ["id_no","case_no","code"].some(f=>prior[f] && record[f] && prior[f] !== record[f])) {
      return {ok:false,message:"仁寶分頁資料有衝突，請重新整理後再同步。"};
    }
    unique.set(key, {...prior,...record});
  }
  const allRecords = [...unique.values(), ...details.values()];
  if (!allRecords.length) return {ok: false, message: "目前仁寶頁面沒有可同步的個案或員工資料。"};

  const config = await settings();
  const icareUrl = normalizeBaseUrl(config.icareUrl);
  const icareTab = await targetTab(icareUrl);
  if (!icareTab) return {ok: false, message: `找不到已登入的 i 照護視窗（${icareUrl}）。`};
  let result;
  try {
    // Ask the iCare page to submit in its own origin. This keeps its normal
    // SameSite session cookie and CSRF token; the extension never handles the
    // user's password or session cookie directly.
    result = await chrome.tabs.sendMessage(icareTab.id, {type: "SYNC_RECORDS", records: allRecords, sourceUrl: "https://luna.compal-health.com/"});
  } catch (_error) {
    return {ok: false, message: "無法在 i 照護頁面完成同步，請重新整理 i 照護頁面。"};
  }
  const {created=0,updated=0,skipped=0,errors=0} = result || {};
  const saved = {at: new Date().toISOString(), ok: Boolean(result?.ok), created, updated, errors,
    message: result?.message || (result?.errors !== undefined ?
      `新增 ${created}、更新 ${updated}、略過 ${skipped}、失敗 ${errors}` : "請先登入 i 照護，並重新整理頁面。")};
  await chrome.storage.local.set({lastResult: saved});
  return saved;
}

async function configureAlarm() {
  const config = await settings();
  await chrome.alarms.clear(ALARM_NAME);
  if (config.autoSync) chrome.alarms.create(ALARM_NAME, {periodInMinutes: Math.max(5, Number(config.intervalMinutes) || 15)});
}

chrome.runtime.onInstalled.addListener(async () => {
  await configureAlarm();
  await chrome.storage.local.set({lastResult: {at: new Date().toISOString(), ok: true, message: "同步助手已安裝。"}});
});

chrome.runtime.onStartup.addListener(configureAlarm);
chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === ALARM_NAME) syncOnce().catch(() => {});
});

chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  if (changeInfo.status === "complete" && (tab.url?.startsWith("https://luna.compal-health.com/") &&
      /\/(case|client|employee|staff)\/?(?:[?#]|$)/i.test(tab.url) || /\/(clients|employees|dashboard)\/?(?:[?#]|$)/.test(tab.url || "") &&
      normalizeBaseUrl(tab.url) === new URL(tab.url).origin)) {
    setTimeout(() => settings().then((config) => config.autoSync && syncOnce()).catch(() => {}), 1800);
  }
});

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message?.type === "SYNC_NOW") {
    settings().then(config => {
      if (_sender.tab && new URL(_sender.tab.url).origin !== normalizeBaseUrl(config.icareUrl)) {
        return {ok:false, message:"同步助手設定的網址與這個頁面不同。請先確認 i 照護網址。"};
      }
      return syncOnce(true);
    }).then(sendResponse).catch((error) => sendResponse({ok: false, message: error.message || "同步失敗。"}));
    return true;
  }
  if (message?.type === "GET_STATUS") {
    settings().then(sendResponse);
    return true;
  }
  if (message?.type === "SAVE_SETTINGS") {
    if (!normalizeBaseUrl(message.icareUrl)) {
      sendResponse({ok:false, message:"請確認 i 照護網址。"});
      return false;
    }
    chrome.storage.local.set({icareUrl: normalizeBaseUrl(message.icareUrl), autoSync: Boolean(message.autoSync), intervalMinutes: Number(message.intervalMinutes) || 15}).then(async () => {
      await configureAlarm();
      sendResponse({ok: true});
    });
    return true;
  }
  return false;
});
