document.addEventListener("click", (event) => {
  if (event.target.matches(".flash")) event.target.remove();
  if (event.target.matches("[data-edit-item]")) {
    const item = JSON.parse(event.target.dataset.editItem);
    const form = event.target.closest("section").querySelector("form.inline-form");
    form.elements.item_id.value = item.id;
    form.elements.code.value = item.code;
    form.elements.name.value = item.name;
    form.elements.item_type.value = item.type;
    form.elements.unit_minutes.value = item.minutes;
    form.elements.price.value = item.price;
    form.elements.active.checked = item.active;
    form.scrollIntoView({ behavior: "smooth", block: "center" });
  }
});

// Keep the original select as the form value and dispatch its normal change event.
document.querySelectorAll('.report-inputs select, .client-page-heading-tools select').forEach(select => {
  if (select.options.length < 8 || select.multiple) return;
  const wrapper = document.createElement('span');
  wrapper.className = 'searchable-choice';
  const input = document.createElement('input');
  const popup = document.createElement('div');
  popup.hidden = true;
  input.autocomplete = 'off';
  input.setAttribute('aria-label',select.getAttribute('aria-label') || select.parentElement.firstChild.textContent.trim());
  input.setAttribute('role','combobox');
  input.setAttribute('aria-expanded','false');
  popup.setAttribute('role','listbox');
  const current = () => select.selectedOptions[0]?.text || '';
  const close = () => {
    input.value = current();
    popup.hidden = true;
    input.setAttribute('aria-expanded','false');
  };
  function choose(option) {
    select.selectedIndex = option.index;
    close();
    select.dispatchEvent(new Event('change',{bubbles:true}));
  }
  function open(query) {
    popup.replaceChildren();
    const matching = [...select.options].filter(o => !o.disabled && o.text.toLowerCase().includes(query.toLowerCase()));
    for (const option of matching) {
      const b = document.createElement('button');
      b.type = 'button';
      b.tabIndex = -1;
      b.setAttribute('role','option');
      b.textContent = option.text;
      b.onmousedown = e => e.preventDefault();
      b.onclick = e => { e.preventDefault(); choose(option); };
      if (option.selected) b.className = 'active';
      popup.append(b);
    }
    if (!matching.length) popup.textContent = '查無資料';
    popup.hidden = false;
    input.setAttribute('aria-expanded','true');
  }
  input.onfocus = () => { input.select(); open(''); };
  input.onclick = () => { if (popup.hidden) {input.select();open('');} };
  input.oninput = () => open(input.value);
  input.onblur = close;
  input.onkeydown = e => {
    if (!['ArrowDown','ArrowUp','Enter','Escape'].includes(e.key) || e.isComposing) return;
    e.preventDefault();
    if (e.key==='Escape') return close();
    if (popup.hidden) return open('');
    const active = popup.querySelector('.active');
    if (e.key==='Enter') return (active || popup.firstElementChild)?.click();
    const next = e.key==='ArrowDown' ? active?.nextElementSibling || popup.firstElementChild :
      active?.previousElementSibling || popup.lastElementChild;
    active?.classList.remove('active');
    next?.classList.add('active');
    next?.scrollIntoView({block:'nearest'});
  };
  select.hidden = true;
  select.after(wrapper);
  wrapper.append(input,popup);
  select.addEventListener('change',close);
  select.form?.addEventListener('reset',()=>setTimeout(close,0));
  close();
});

document.querySelectorAll("[data-check-all]").forEach((master) => {
  master.addEventListener("change", () => {
    master.closest("table").querySelectorAll("[data-row-check]").forEach((row) => { if (!row.closest("tr")?.hidden) row.checked = master.checked; });
  });
});

document.querySelectorAll(".sidebar-toggle").forEach((button) => {
  button.addEventListener("click", () => {
    if (window.matchMedia("(max-width: 900px)").matches) {
      document.body.classList.toggle("sidebar-open");
    } else {
      document.body.classList.toggle("sidebar-collapsed");
    }
    const expanded = window.matchMedia("(max-width: 900px)").matches
      ? document.body.classList.contains("sidebar-open")
      : !document.body.classList.contains("sidebar-collapsed");
    button.setAttribute("aria-expanded", String(expanded));
    button.setAttribute("aria-label", expanded ? "收合選單" : "展開選單");
  });
});

document.querySelectorAll("[data-toggle-target]").forEach((button) => {
  button.addEventListener("click", () => {
    const target = document.getElementById(button.dataset.toggleTarget);
    if (target) {
      target.hidden = !target.hidden;
      target.querySelectorAll("[data-drawer-control]").forEach((control) => { control.disabled = target.hidden; });
    }
  });
});

document.querySelectorAll("[data-select-all]").forEach((button) => {
  if (button.matches('input[type="checkbox"]')) {
    button.addEventListener("change", () => {
      document.querySelectorAll(`.${button.dataset.selectAll}`).forEach((checkbox) => { checkbox.checked = button.checked; });
    });
    return;
  }
  button.addEventListener("click", () => {
    const form = button.closest("form");
    if (!form) return;
    form.querySelectorAll("[data-row-check]").forEach((checkbox) => { checkbox.checked = true; });
    const master = form.querySelector("[data-check-all]");
    if (master) master.checked = true;
  });
});

document.querySelectorAll("[data-message-kind]").forEach((button) => {
  button.addEventListener("click", () => {
    const form = document.getElementById(button.dataset.toggleTarget);
    const select = form?.querySelector('[name="message_type"]');
    if (select) select.value = button.dataset.messageKind;
  });
});

document.querySelectorAll("[data-tabs]").forEach((tabs) => {
  const activateTab = (tab, shouldScroll = true) => {
    const panel = document.getElementById(tab.dataset.tabTarget);
    if (!panel) return false;
    const scope = tabs.parentElement || document;
    scope.querySelectorAll(".tab-panel").forEach((item) => { item.hidden = item !== panel; });
    tabs.querySelectorAll("[data-tab-target]").forEach((item) => {
      item.classList.toggle("active", item === tab);
      item.setAttribute("aria-selected", String(item === tab));
    });
    if (shouldScroll) panel.scrollIntoView({ behavior: "instant", block: "start" });
    return true;
  };
  tabs.querySelectorAll("[data-tab-target]").forEach((tab) => {
    tab.addEventListener("click", (event) => {
      if (!document.getElementById(tab.dataset.tabTarget)) return;
      event.preventDefault();
      history.replaceState(null, "", `#${tab.dataset.tabTarget}`);
      activateTab(tab);
    });
  });
  const hash = window.location.hash.slice(1);
  const initialTab = Array.from(tabs.querySelectorAll("[data-tab-target]")).find((tab) => tab.dataset.tabTarget === hash);
  if (initialTab) activateTab(initialTab, false);
});

document.querySelectorAll("[data-toggle-stats]").forEach((checkbox) => {
  checkbox.addEventListener("change", () => {
    document.querySelectorAll("[data-shift-stats]").forEach((table) => { table.hidden = !checkbox.checked; });
  });
});

document.querySelectorAll("[data-toggle-pending]").forEach((checkbox) => {
  const apply = () => {
    document.querySelectorAll("[data-pending-row]").forEach((item) => {
      item.hidden = !checkbox.checked;
    });
  };
  checkbox.addEventListener("change", apply);
  apply();
});

document.querySelectorAll("[data-location-layer]").forEach((checkbox) => {
  checkbox.addEventListener("change", () => {
    const kind = checkbox.dataset.locationLayer;
    document.querySelectorAll(`[data-location-kind="${kind}"], .marker-${kind}`).forEach((item) => { item.hidden = !checkbox.checked; });
  });
});

document.querySelectorAll("[data-schedule-form]").forEach((form) => {
  const client = form.querySelector("[data-schedule-client]");
  const clientSearch = form.querySelector("[data-schedule-client-search]");
  const clientOptions = Array.from(form.querySelectorAll("#schedule-client-options option"));
  const scheduleStart = form.elements.start_time;
  const scheduleEnd = form.elements.end_time;
  const itemGrid = form.querySelector("[data-schedule-item-grid]");
  const itemTemplate = form.querySelector("[data-schedule-item-template]");
  const addItem = form.querySelector("[data-add-schedule-item]");
  let currentDefaults = {};

  const syncClientSelection = () => {
    const match = clientOptions.find((option) => option.value === clientSearch.value.trim());
    const nextValue = match?.dataset.clientId || "";
    if (client.value !== nextValue) {
      client.value = nextValue;
      client.dispatchEvent(new Event("change"));
    }
  };

  clientSearch?.addEventListener("input", syncClientSelection);
  clientSearch?.addEventListener("change", syncClientSelection);
  const scheduleType = form.querySelector("[data-schedule-type]");
  const recurrenceOptions = form.querySelector("[data-recurrence-options]");
  const recurrenceType = form.querySelector("[data-recurrence-type]");
  const recurrenceWeekday = form.querySelector("[data-recurrence-weekday]");
  const recurrenceEnd = form.querySelector("[data-recurrence-end]");
  const existingSchedule = form.dataset.scheduleExisting === "1";

  const updateRecurrenceOptions = () => {
    const recurring = scheduleType?.value === "週期排班";
    if (!recurrenceOptions) return;
    recurrenceOptions.hidden = !recurring;
    recurrenceOptions.querySelectorAll("select,input").forEach((field) => {
      field.disabled = !recurring || existingSchedule;
    });
    if (recurring && !existingSchedule) recurrenceEnd.required = true;
    const monthly = recurrenceType?.value === "monthly";
    if (recurrenceWeekday) recurrenceWeekday.hidden = monthly;
    recurrenceWeekday?.querySelectorAll("input").forEach((weekdayInput) => {
      weekdayInput.disabled = !recurring || existingSchedule || monthly;
    });
  };

  scheduleType?.addEventListener("change", updateRecurrenceOptions);
  recurrenceType?.addEventListener("change", updateRecurrenceOptions);
  updateRecurrenceOptions();

  const itemRows = () => Array.from(itemGrid.querySelectorAll("[data-schedule-item-row]"));

  const timeToMinutes = (value) => {
    if (!value) return null;
    const [hours, minutes] = value.split(":").map(Number);
    return (hours * 60) + minutes;
  };

  const minutesToTime = (value) => {
    const safeValue = Math.min(value, (23 * 60) + 59);
    return `${String(Math.floor(safeValue / 60)).padStart(2, "0")}:${String(safeValue % 60).padStart(2, "0")}`;
  };

  const recalculateItemTimes = () => {
    let cursor = timeToMinutes(scheduleStart.value);
    if (cursor === null) return;
    let hasItems = false;
    itemRows().forEach((row) => {
      const select = row.querySelector("[data-schedule-item]");
      const start = row.querySelector("[data-schedule-item-start]");
      const end = row.querySelector("[data-schedule-item-end]");
      const quantity = Number(row.querySelector("[data-schedule-quantity]").value || 0);
      const unitMinutes = Number(row.querySelector("[data-schedule-minutes]").value || 0);
      const totalMinutes = quantity * unitMinutes;
      const totalLabel = row.querySelector("[data-schedule-total-minutes]");
      if (!select.value || totalMinutes <= 0) {
        totalLabel.textContent = "請選擇項目並輸入有效數量";
        return;
      }
      hasItems = true;
      start.value = minutesToTime(cursor);
      cursor += totalMinutes;
      end.value = minutesToTime(cursor);
      totalLabel.textContent = `總計 ${totalMinutes} 分鐘（${unitMinutes} × ${quantity}）`;
    });
    if (hasItems) scheduleEnd.value = minutesToTime(cursor);
  };

  const reindexRows = () => {
    const rows = itemRows();
    rows.forEach((row, index) => {
      row.querySelector("[data-item-number]").textContent = String(index + 1);
      row.querySelector("[data-schedule-item]").required = index === 0;
      row.querySelector('[name="merge_surcharges"]').value = String(index);
      row.querySelector("[data-remove-schedule-item]").disabled = rows.length === 1;
    });
  };

  const bindItemRow = (row) => {
    const select = row.querySelector("[data-schedule-item]");
    const minutes = row.querySelector("[data-schedule-minutes]");
    const quantity = row.querySelector("[data-schedule-quantity]");
    select.addEventListener("change", () => {
      minutes.value = currentDefaults[select.value] || select.selectedOptions[0]?.dataset.defaultMinutes || "";
      recalculateItemTimes();
    });
    minutes.addEventListener("input", recalculateItemTimes);
    quantity.addEventListener("input", recalculateItemTimes);
    row.querySelector("[data-remove-schedule-item]").addEventListener("click", () => {
      if (itemRows().length === 1) return;
      row.remove();
      reindexRows();
      recalculateItemTimes();
    });
  };

  const applyDefaults = (defaults) => {
    currentDefaults = defaults;
    itemRows().forEach((row) => {
      const select = row.querySelector("[data-schedule-item]");
      if (!select.value) return;
      const minutes = row.querySelector("[data-schedule-minutes]");
      minutes.value = defaults[select.value] || select.selectedOptions[0]?.dataset.defaultMinutes || minutes.value;
    });
    recalculateItemTimes();
  };

  itemRows().forEach(bindItemRow);
  reindexRows();
  scheduleStart.addEventListener("change", recalculateItemTimes);
  recalculateItemTimes();

  addItem?.addEventListener("click", () => {
    const row = itemTemplate.content.firstElementChild.cloneNode(true);
    itemGrid.appendChild(row);
    bindItemRow(row);
    reindexRows();
    recalculateItemTimes();
    row.querySelector("[data-schedule-item]").focus();
  });

  client?.addEventListener("change", async () => {
    if (!client.value) return;
    const endpoint = form.dataset.serviceTimeUrl.replace("/0/", `/${client.value}/`);
    const response = await fetch(endpoint, { headers: { Accept: "application/json" } });
    if (response.ok) applyDefaults((await response.json()).minutes || {});
  });

  form.addEventListener("submit", async (event) => {
    const allowOverlap = form.querySelector("[data-allow-overlap]");
    if (allowOverlap.value === "1") return;
    syncClientSelection();
    if (!client.value) {
      event.preventDefault();
      window.alert("請從建議清單選擇有效的個案姓名或案號。");
      clientSearch.focus();
      return;
    }
    event.preventDefault();
    try {
      const response = await fetch(form.dataset.conflictUrl, {
        method: "POST",
        body: new FormData(form),
        headers: { Accept: "application/json" },
      });
      if (!response.ok) throw new Error("conflict check failed");
      const result = await response.json();
      if (result.has_conflict) {
        const dates = result.dates.slice(0, 8).join("、");
        const suffix = result.dates.length > 8 ? ` 等 ${result.count} 個日期` : "";
        if (!window.confirm(`警示：${dates}${suffix} 與既有個案或居服員班表重疊。仍要儲存嗎？`)) return;
        allowOverlap.value = "1";
      }
      HTMLFormElement.prototype.submit.call(form);
    } catch (_) {
      if (window.confirm("目前無法完成重疊預檢，仍要送出排班嗎？")) {
        allowOverlap.value = "1";
        HTMLFormElement.prototype.submit.call(form);
      }
    }
  });
});

document.querySelectorAll("[data-enable-edit]").forEach((button) => {
  button.addEventListener("click", () => {
    const form = button.closest("[data-edit-form]");
    if (!form) return;
    form.querySelectorAll("input:disabled, select:disabled, textarea:disabled").forEach((field) => { field.disabled = false; });
    button.hidden = true;
    const save = form.querySelector("[data-save-edit]");
    if (save) save.hidden = false;
  });
});

document.querySelectorAll("[data-expand-all]").forEach((button) => {
  button.addEventListener("click", () => document.querySelectorAll(`.${button.dataset.expandAll}`).forEach((item) => { item.hidden = false; }));
});
document.querySelectorAll("[data-collapse-all]").forEach((button) => {
  button.addEventListener("click", () => document.querySelectorAll(`.${button.dataset.collapseAll}`).forEach((item) => { item.hidden = true; }));
});

document.querySelectorAll("[data-report-year]").forEach((yearInput) => {
  yearInput.addEventListener("change", () => {
    const month = yearInput.form?.querySelector("[data-report-month]");
    if (!month || !/^\d{4}$/.test(yearInput.value)) return;
    month.querySelectorAll("option").forEach((option) => {
      option.value = `${yearInput.value}-${option.value.slice(-2)}`;
    });
  });
});

document.querySelectorAll("[data-column-setting]").forEach((checkbox) => {
  const table = document.getElementById(checkbox.dataset.columnSetting);
  const index = Number(checkbox.dataset.columnIndex);
  const key = `columns:${checkbox.dataset.columnSetting}:${index}`;
  const apply = () => {
    table?.querySelectorAll("tr").forEach((row) => {
      if (row.cells[index]) row.cells[index].hidden = !checkbox.checked;
    });
    if (table?.id === "employee-table") {
      const width = [...table.tHead.rows[0].cells].reduce((sum,cell) =>
        sum + (cell.hidden ? 0 : parseFloat(getComputedStyle(cell).getPropertyValue('--col-width'))), 1);
      table.style.setProperty('width', width + 'px', 'important');
    }
  };
  const saved = localStorage.getItem(key);
  checkbox.checked = saved ? saved !== "hidden" : !(table?.id === "employee-table" && index >= 15);
  checkbox.addEventListener("change", () => {
    localStorage.setItem(key, checkbox.checked ? "visible" : "hidden");
    apply();
  });
  apply();
});

document.querySelectorAll("[data-visit-period-type]").forEach((select) => {
  const applyPeriod = () => {
    const form = select.form;
    form?.querySelectorAll("[data-visit-period]").forEach((label) => {
      const active = label.dataset.visitPeriod === select.value;
      label.hidden = !active;
      label.querySelectorAll("input,select").forEach((control) => { control.disabled = !active; });
    });
  };
  select.addEventListener("change", () => {
    applyPeriod();
    select.form?.submit();
  });
  applyPeriod();
});

document.querySelectorAll("[data-forms-period]").forEach((select) => {
  const applyPeriod = () => {
    const form = select.form;
    form?.querySelectorAll("label[data-forms-period]").forEach((label) => {
      const active = label.dataset.formsPeriod === select.value;
      label.hidden = !active;
      label.querySelectorAll("input,select").forEach((control) => { control.disabled = !active; });
    });
  };
  select.addEventListener("change", applyPeriod);
  applyPeriod();
});

document.querySelectorAll("table [data-table-filter-column]").forEach((control) => {
  const table = control.closest("table");
  const applyFilters = () => {
    const filters = [...table.querySelectorAll("[data-table-filter-column]")].map((item) => ({
      column: Number(item.dataset.tableFilterColumn),
      value: item.value.trim().toLowerCase(),
    })).filter((item) => item.value);
    table.querySelectorAll("tbody tr").forEach((row) => {
      row.hidden = filters.some((filter) => {
        const value = (row.cells[filter.column]?.textContent || "").trim().toLowerCase();
        return !value.includes(filter.value);
      });
    });
  };
  control.addEventListener(control.matches("select") ? "change" : "input", applyFilters);
});

document.querySelectorAll("[data-scroll-proxy-for]").forEach((proxy) => {
  const target = document.getElementById(proxy.dataset.scrollProxyFor);
  const spacer = proxy.firstElementChild;
  if (!target || !spacer) return;
  let syncing = false;
  const update = () => {
    proxy.hidden = target.scrollWidth <= target.clientWidth + 1;
    if (!proxy.hidden) spacer.style.width = `${target.scrollWidth + proxy.clientWidth - target.clientWidth}px`;
    proxy.scrollLeft = target.scrollLeft;
  };
  proxy.addEventListener("scroll", () => {
    if (syncing) return;
    syncing = true;
    target.scrollLeft = proxy.scrollLeft;
    syncing = false;
  });
  target.addEventListener("scroll", () => {
    if (syncing) return;
    syncing = true;
    proxy.scrollLeft = target.scrollLeft;
    syncing = false;
  });
  if (window.ResizeObserver) {
    const observer = new ResizeObserver(update);
    observer.observe(target);
    if (target.firstElementChild) observer.observe(target.firstElementChild);
  }
  window.addEventListener("resize", update);
  update();
});

document.querySelectorAll("[data-selection-form]").forEach((form) => {
  const rows = [...form.querySelectorAll("[data-row-check]")];
  const master = form.querySelector("[data-check-all]");
  const bar = form.querySelector("[data-selection-bar]");
  const count = form.querySelector("[data-selected-count]");
  const updateSelection = () => {
    const selected = rows.filter((row) => row.checked).length;
    if (count) count.textContent = String(selected);
    if (bar) bar.hidden = selected === 0;
    if (master) {
      master.checked = rows.length > 0 && selected === rows.length;
      master.indeterminate = selected > 0 && selected < rows.length;
    }
  };
  form.addEventListener("change", (event) => {
    if (event.target.matches("[data-row-check], [data-check-all]")) window.setTimeout(updateSelection, 0);
  });
  form.querySelectorAll("[data-select-all]").forEach((button) => button.addEventListener("click", () => window.setTimeout(updateSelection, 0)));
  form.querySelectorAll("[data-clear-selection]").forEach((button) => button.addEventListener("click", () => {
    rows.forEach((row) => { row.checked = false; });
    updateSelection();
  }));
  updateSelection();
});

document.querySelectorAll("[data-dirty-form]").forEach((form) => {
  let dirty = false;
  let submitting = false;
  form.addEventListener("input", () => { dirty = true; });
  form.addEventListener("change", () => { dirty = true; });
  form.addEventListener("submit", () => { submitting = true; });
  window.addEventListener("beforeunload", (event) => {
    if (!dirty || submitting) return;
    event.preventDefault();
    event.returnValue = "";
  });
});

document.querySelectorAll("[data-confirm-status]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    const selected = form.querySelector('[name="status"]:checked');
    if (!selected) return;
    const reason = form.querySelector('[name="reason"]');
    if (["暫停", "結案"].includes(selected.value) && !reason?.value.trim()) {
      event.preventDefault();
      reason?.setCustomValidity(`請填寫${selected.value}原因。`);
      reason?.reportValidity();
      return;
    }
    reason?.setCustomValidity("");
    if (!window.confirm(`確定將個案狀態變更為「${selected.value}」？`)) event.preventDefault();
  });
});

document.querySelectorAll("[data-location-map]").forEach((element) => {
  if (!window.L) return;
  const escapeHtml = (value) => String(value || "").replace(/[&<>"']/g, (character) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[character]));
  const source = element.querySelector("[data-location-points]");
  const points = JSON.parse(source?.textContent || "[]");
  source?.remove();
  const map = L.map(element, { zoomControl: true }).setView([23.7, 120.9], 7);
  const tiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(map);
  const notice = document.createElement("div");
  notice.setAttribute("role", "status");
  notice.style.cssText = "position:absolute;z-index:800;top:12px;right:12px;background:white;padding:6px";
  notice.textContent = "街道底圖載入失敗，仍可點選位置標記。";
  tiles.on("tileerror", () => element.append(notice));
  tiles.on("load", () => { if (!element.querySelector(".leaflet-tile:not(.leaflet-tile-loaded)")) notice.remove(); });
  const colors = { employee: "#6e78bd", client: "#66ad68", service: "#59baba", unfinished: "#e7df4e" };
  const layers = Object.fromEntries(Object.keys(colors).map((kind) => [kind, L.layerGroup().addTo(map)]));
  const bounds = [];
  points.forEach((point) => {
    const icon = L.divIcon({ className: "care-map-icon", html: `<span style="background:${colors[point.kind] || '#555'}"></span>`, iconSize: [18, 18], iconAnchor: [9, 9] });
    const marker = L.marker([point.lat, point.lng], { icon }).bindPopup(`<strong>${escapeHtml(point.name)}</strong><br>${escapeHtml(point.code)}<br>${escapeHtml(point.address)}<br><a href="${escapeHtml(point.url)}" target="_blank" rel="noopener">查看資料</a>`);
    marker.addTo(layers[point.kind] || layers.service);
    bounds.push([point.lat, point.lng]);
  });
  if (bounds.length) map.fitBounds(bounds, { padding: [35, 35], maxZoom: 16 });
  document.querySelectorAll("[data-map-layer]").forEach((checkbox) => checkbox.addEventListener("change", () => {
    const layer = layers[checkbox.dataset.mapLayer];
    if (!layer) return;
    if (checkbox.checked) layer.addTo(map); else map.removeLayer(layer);
  }));
});

document.querySelectorAll('[data-paged], .dashboard-reminder-column table').forEach(table => {
  const rows = Array.from(table.tBodies[0]?.rows || []);
  if (rows.length < 2) return;
  let page = 1;
  const nav = document.createElement('nav');
  nav.className = 'list-pager';
  const size = document.createElement('select');
  size.setAttribute('aria-label', '每頁筆數');
  [10,20,50,100].forEach(n => size.add(new Option(n,n)));
  const redraw = () => {
    const count = Math.ceil(rows.length / Number(size.value));
    rows.forEach((row,i) => row.hidden = Math.floor(i / Number(size.value)) !== page - 1);
    table.querySelectorAll('[data-check-all],[data-row-check]').forEach(c => c.checked = false);
    nav.replaceChildren(size);
    function go(label, n) {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = label;
      button.disabled = n === page;
      button.onclick = () => { page = n; redraw(); };
      nav.append(button);
    }
    if (page > 1) go('‹',page-1);
    for (let i=Math.max(1,page-2); i<=Math.min(count,page+2); i++) go(i,i);
    if (page < count) go('›',page+1);
  };
  size.onchange = () => { page = 1; redraw(); };
  (table.closest('.table-scroll') || table).after(nav);
  redraw();
});
document.querySelectorAll('.care-plan-menu').forEach(menu => {
  document.addEventListener('click', e => { if (!menu.contains(e.target)) menu.open = false; });
  menu.onkeydown = e => { if (e.key === 'Escape') menu.open = false; };
});
const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content;
if (csrfToken) {
  document.querySelectorAll('form[method="post" i]').forEach((form) => {
    if (form.querySelector('[name="csrf_token"]')) return;
    const input = document.createElement("input");
    input.type = "hidden";
    input.name = "csrf_token";
    input.value = csrfToken;
    form.prepend(input);
  });
}

document.querySelectorAll(".luna-sidebar a.active").forEach((link) => link.setAttribute("aria-current", "page"));

document.querySelectorAll("[data-trend-chart]").forEach((chart) => {
  const columns = [...chart.querySelectorAll(".bar-col")];
  const buttons = [...chart.querySelectorAll("[data-trend-metric]")];
  const labels = { scheduled: "排班", completed: "完成", minutes: "分鐘", revenue: "營收" };
  const format = (metric, value) => metric === "revenue" ? `$${Number(value || 0).toLocaleString()}` : metric === "minutes" ? `${(Number(value || 0) / 60).toFixed(1)} 小時` : String(value || 0);
  const render = (metric) => {
    const values = columns.map((column) => Number(column.dataset[metric] || 0));
    const max = Math.max(...values, 1);
    columns.forEach((column, index) => {
      const value = values[index];
      const bar = column.querySelector(".bar");
      const label = column.querySelector("[data-trend-value]");
      if (bar) {
        bar.style.height = `${20 + Math.round(value / max * 150)}px`;
        bar.title = `${labels[metric]} ${format(metric, value)}`;
      }
      if (label) label.textContent = format(metric, value);
    });
    buttons.forEach((button) => {
      const active = button.dataset.trendMetric === metric;
      button.classList.toggle("active", active);
      button.classList.toggle("ghost", !active);
      button.setAttribute("aria-pressed", active ? "true" : "false");
    });
  };
  buttons.forEach((button) => button.addEventListener("click", () => render(button.dataset.trendMetric)));
  render("scheduled");
});
