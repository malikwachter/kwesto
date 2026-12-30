// Kwesto – the interface, loaded last: login, jumps (/#go=…), what happens on a
// click, input or form (every button has data-action="…"), and the start.

// ------------------------------------------------------------------ Login
let signupOpen = false;   // from /api/logged-in: the admin lets anybody create an account

function showLogin() {
  // The old state goes: a jump link (/#go=new) would otherwise draw the last account's page and open
  // its form over the login. Open popups close for the same reason (they sit outside #app).
  forgetSettings();
  helpHome();
  S = null;
  logouts++;
  unanswered.clear();   // there may be a password in it
  tourDrop();
  stageDrop();
  luckyDrop();
  outageDrop();
  serverDrop();
  document.querySelectorAll("dialog[open]").forEach((box) => box.close());
  $("#app").hidden = true;
  $("#battle").hidden = true;
  Battle.halt();   // hidden is not stopped: pointer, battle sound and the app's "keep awake" would go on
  EncounterFight.stop();
  $("#login").hidden = false;
  showSignup(false, false);
  showCodeStep(false);
  totpSetup = totpCodes = null;   // never shown to the next person who logs in on this browser
  $("#login-signup").hidden = !signupOpen;
  $("#login-legal").innerHTML = legalLinks();
  $("#login-license").innerHTML = licenseNote();   // again: the account's language may be another than at the start
  $("#signup-form .signup-legal").innerHTML = legalLinks();
  // The login page always stays usable, and the next person on this browser doesn't get your CSS.
  applyOwnCss("", false);
  try { [CSS_STORAGE, STAGE_STORAGE].forEach((key) => localStorage.removeItem(key)); } catch { /* blocked: nothing kept anyway */ }
  try { sessionStorage.removeItem(TAB_STORAGE); } catch { /* the next login opens on its own start page */ }
}

// With two-factor login the server answers the right password with "error.code_required": then the
// code field shows, and the next try sends name, password and code together.
$("#login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.target;
  const asking = !$("#login-code").hidden;
  try {
    const r = await api("/api/login", { name: form.username.value, password: form.password.value,
      ...(asking ? { code: form.code.value } : {}) });
    form.reset();
    showCodeStep(false);
    await forgetStored();   // maybe another account was logged in on this device before
    if (r.recovery_left !== undefined) toast(t("login.recovery_used", { count: r.recovery_left }));
    await load();
  } catch (err) {
    if (err.key === "error.code_required") return showCodeStep(true);
    toast(err.message, "error");
    if (asking) form.code.select();
  }
});

function showCodeStep(on, recovery = false) {
  const form = $("#login-form");
  $("#login-code").hidden = !on;
  form.code.required = on;
  form.code.inputMode = recovery ? "text" : "numeric";
  form.code.placeholder = t(recovery ? "login.recovery_code" : "login.code");
  form.username.readOnly = form.password.readOnly = on;   // the code belongs to this name and password
  if (on) { form.code.value = ""; form.code.focus(); }
}

// The login card or, with open sign-up, the card for a new account in its place.
function showSignup(on, focus = true) {
  $("#login-form").hidden = on;
  $("#signup-form").hidden = !on;
  if (focus) (on ? $("#signup-form") : $("#login-form")).username.focus();
}

$("#signup-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.target;
  if (form.password.value !== form.repeat.value) return toast(t("error.passwords_differ"), "error");
  try {
    await api("/api/signup", { name: form.username.value, password: form.password.value });
    form.reset();
    await load();
  } catch (err) {
    toast(err.message, "error");
    if (err.key === "error.signup_closed") {   // switched off meanwhile: back to the login
      signupOpen = false;
      showLogin();
    }
  }
});

// ------------------------------------------------------------------ Jumps (/#go=…)
// A link like /#go=new&title=…&note=… opens one part of the page right away: the shortcuts of the
// installed web app (manifest) and of the Android app, and the app's "share to Kwesto".
// Behind the #, so a shared text never travels to the server or into its log.
// "new" only fills in the quest form: the player still taps "Create" (nothing is made by itself).
// "close" asks "close the day?" (the app's "all done" celebration): nothing happens without a yes.
// "hero" opens the hero page with the badges (the app's notification "new badge").
// "shop" opens the shop with the rewards (the app's notification "enough gold for your goal").
const JUMPS = ["new", "today", "battle", "close", "hero", "shop", "encounter", "idea"];
// The Android app asks for this list: a server without it gets no shortcuts there.
globalThis.kwestoJumps = JUMPS;

// Whose pet the app draws at pull to refresh, with the names of "hero" in /api/widget. Only reads: called at every touch.
globalThis.kwestoPet = () => S ? { pet: S.pet ? { species: S.pet.species, age: S.pet.age, mood: S.pet.mood, sad: S.pet.sad } : null, egg: !!S.egg } : null;

// Android's back gesture: the app asks the page first. Closes the topmost open thing (a dialog, the ☰ menu,
// the battle) or goes one step back in the settings, the statistics or the help's search, and returns true; false when nothing was open, then the app goes back itself.
globalThis.kwestoBack = () => {
  const dialogs = document.querySelectorAll("dialog[open]");
  if (dialogs.length) { dialogs[dialogs.length - 1].close(); return true; }
  const popover = document.querySelector(":popover-open");
  if (popover) { popover.hidePopover(); return true; }
  if (!$("#battle").hidden) { Battle.close(); return true; }
  return settingsBack() || helpBack() || statsBack();
};
// Would back do something on the page although no popup is open? For the app, to know whether to ask
// kwestoBack at all (else Android's own back leaves the page). The settings and the statistics on a phone and the help's search have such steps.
globalThis.kwestoCanGoBack = () => settingsCanGoBack() || helpCanGoBack() || statsCanGoBack();
let pendingJump = null;   // came before the login: done after the first draw()

function readJump() {
  if (!location.hash.startsWith("#go=")) return null;
  const p = new URLSearchParams(location.hash.slice(1));
  // Away with it: the same jump again (a second share) must count as a change of the address.
  history.replaceState(null, "", location.pathname + location.search);
  if (!JUMPS.includes(p.get("go"))) return null;
  return { go: p.get("go"), title: p.get("title") || "", note: p.get("note") || "" };
}

async function jump(j) {
  if (!j) return;
  if (!S) { pendingJump = j; return; }   // still on the login page
  if (tour) tourEnd();   // a running tour ends (as seen); the jump's page opens without one, it comes next time
  if (j.go === "hero" || j.go === "shop") {
    if (await leaveDrafts(j.go)) openTab(j.go, false);
    return;
  }
  if (!(await leaveDrafts("quests"))) return;   // typed text elsewhere: ask first, like a tab tap
  projectOpen = null;   // "today" means the quest list, not a project's own view
  drawQuests();
  openTab("quests", false);
  if (j.go === "battle") Battle.open();   // no battle waiting: it says so itself
  if (j.go === "encounter" && S.encounter) openEncounter();   // gone meanwhile: the quest list is enough
  if (j.go === "close" && !S.closed) await closeDay();   // closed already: the list shows it
  if (j.go === "new" || j.go === "idea") {
    openQuestForm(null);
    if (j.go === "idea") { questForm.kind.value = "idea"; updateForm(); }
    // Cut like the server does (TITLE_MAX, NOTE_MAX in game/knobs.py). Set after openQuestForm(), so the
    // shared text counts as unsaved: closing the form asks before it is lost.
    questForm.title.value = j.title.replace(/\s+/g, " ").trim().slice(0, 100);
    questForm.note.value = j.note.trim().slice(0, S.limits.note_max);
    updateForm();
    offerMulti(j.title, j.note);   // a shared list: "one quest per line?" (nothing made yet)
  }
}
globalThis.addEventListener("hashchange", () => jump(readJump()));

// The button below the quest list and the jump #go=close: ask, settle today, then the battle.
async function closeDay() {
  if (S.mood?.on) {   // the logbook asks for the day's mood in the same dialog
    const answer = await moodDialog("close");
    if (answer && await run("/api/close-day", { mood: answer.level })) Battle.open();
    return;
  }
  if (await ask(t("confirm.close_day"))) {
    await run("/api/close-day");
    Battle.open();
  }
}

// The archive's search field emptied (also with its ✕): the whole archive again, without Enter.
document.addEventListener("input", (e) => {
  if (e.target.id === "archive-q" && !e.target.value && AR.words) archiveFilter(AR.show, "");
  if (e.target.form?.id === "reward-form" && e.target.name === "price") drawPriceWait();
});

document.addEventListener("submit", async (e) => {
  if (e.target.id === "archive-search") {   // the server searches, so only on Enter or 🔍, not per key
    e.preventDefault();
    archiveFilter(AR.show, e.target.q.value.trim());
  }
  if (e.target.id === "reward-form") {
    e.preventDefault();
    await saveReward();
  }
  if (e.target.id === "pause-form") {
    e.preventDefault();
    const f = e.target;
    await run("/api/pauses", { from: f.from.value, to: f.to.value || f.from.value, on: true });
  }
  if (e.target.id === "account-form") {
    e.preventDefault();
    const f = e.target;
    const confirm = await adminPassword();
    if (confirm && await run("/api/accounts", { name: f.username.value, password: f.password.value, role: f.role.value, ...confirm })) {
      toast(t("settings.account_created"));
    }
  }
  if (e.target.id === "totp-setup-form") {
    e.preventDefault();
    try {
      totpSetup = await api("/api/totp/setup", { password: e.target.password.value });
      draw();
    } catch (err) { toast(err.message, "error"); }
  }
  if (e.target.id === "totp-enable-form") {
    e.preventDefault();
    const r = await run("/api/totp/enable", { code: e.target.code.value });
    if (r) {
      totpSetup = null;
      totpCodes = r.recovery;
      draw();
      toast(t("settings.totp_on_now"));
    }
  }
  if (e.target.id === "ha-token-form") {
    e.preventDefault();
    const r = await run("/api/ha-token", { password: e.target.password.value, code: e.target.code?.value });
    if (r) await ask(t("settings.ha_show"), { level: "info", value: r.token, maxLength: 100 });
  }
  if (e.target.id === "calendar-form") {
    e.preventDefault();
    const r = await run("/api/calendar-link", { password: e.target.password.value, code: e.target.code?.value });
    if (r) showCalendarLink(r.path);
  }
  if (e.target.id === "import-form") {
    e.preventDefault();
    await importFile(e.target);
  }
  if (e.target.id === "delete-account-form") {
    e.preventDefault();
    await deleteOwnAccount(e.target);
  }
  if (e.target.id === "legal-form") {
    e.preventDefault();
    await saveLegal();
  }
  if (e.target.id === "password-form") {
    e.preventDefault();
    if (await run("/api/password", { old: e.target.old.value, new: e.target.new.value })) {
      toast(t("settings.password_changed"));
      loadSessions();   // the other devices are gone from the list now
    }
  }
  if (e.target.id === "sessions-form") {
    e.preventDefault();
    const r = await run("/api/sessions/others/delete", { password: e.target.password.value });
    if (r) {
      toast(t("settings.sessions_ended", { count: r.count }));
      loadSessions();
    }
  }
});

// Role dropdown in the account list: sent as soon as it changes.
document.addEventListener("change", async (e) => {
  const el = e.target;
  if (el.dataset.pref) {   // display settings (see savePref)
    // Form fields always give text: a number setting (weight) goes back to the account as a number.
    const value = el.type === "checkbox" ? el.checked : el.value;
    const kind = typeof prefs[el.dataset.pref];   // … and a yes/no as two buttons (cal_names) as true or false
    savePref(el.dataset.pref, kind === "number" ? Number(value) : kind === "boolean" ? String(value) === "true" : value);
    return;
  }
  if (el.dataset.setting) {   // game and clock settings; refused = show the old value again
    const numbers = ["day_change", "battle_deadline", "week_start"];   // hours and weekdays go as numbers
    const value = numbers.includes(el.dataset.setting) ? Number(el.value) : el.value;
    if (!(await run("/api/settings", { [el.dataset.setting]: value }))) draw();
    return;
  }
  if (el.dataset.appLock) {   // the app decides (unlock first) and answers with fresh capabilities
    if (el.dataset.appLock === "on") {
      el.checked = !el.checked;   // shows the app's value until it answers
      tellApp({ type: "app-lock", on: !el.checked });
    } else tellApp({ type: "app-lock", after: Number(el.value) });
    return;
  }
  if ("appIcon" in el.dataset) {   // the app keeps it and answers with fresh capabilities, too
    el.checked = !el.checked;
    tellApp({ type: "app-icon", on: !el.checked });
    return;
  }
  if ("outageProtect" in el.dataset) return protectOutages(el.checked);
  if ("signup" in el.dataset) {   // open sign-up on/off: asks for the admin's password like account changes
    const confirm = await adminPassword(t(el.checked ? "prompt.signup_on" : "prompt.signup_off"));
    if (!confirm || !(await run("/api/accounts/signup", { open: el.checked, ...confirm }))) draw();
    return;
  }
  const id = el.dataset.role;
  if (!id) return;
  const confirm = await adminPassword(t("prompt.admin_role", { name: byId(S.accounts, id).name }));
  // Cancelled or refused: show the old role again
  if (!confirm || !(await run(`/api/accounts/${id}/role`, { role: e.target.value, ...confirm }))) draw();
});

// ------------------------------------------------------------------ Clicks
// Keyboard: a card or slot with data-action (not a real button) reacts to Enter and Space like a
// click, so everything that opens something works without a mouse. Real buttons do this by themselves.
document.addEventListener("keydown", (e) => {
  if ((e.key !== "Enter" && e.key !== " ") || !e.target.matches?.('[data-action][tabindex="0"]')) return;
  e.preventDefault();   // Space would scroll the page
  e.target.click();
});

document.addEventListener("click", async (e) => {
  const tab = e.target.closest("#tabs button[data-page]");   // not ☰: it only opens the menu (popovertarget)
  if (tab) {
    if (!(await leaveDrafts(tab.dataset.page))) return;   // unsaved fields ask first
    if (tab.dataset.page === "settings" && PHONE.matches) settingsHome();   // a tap on ⚙ always starts at the overview
    if (tab.dataset.page === "stats") statsTopic = null;
    if (tab.dataset.page === "help") helpHome();
    openTab(tab.dataset.page);
    return;
  }
  const el = e.target.closest("[data-action]");
  if (!el || el.disabled) return;
  const id = el.dataset.id;
  switch (el.dataset.action) {
    case "new": openQuestForm(null); break;
    case "series": await openSeries(id); break;
    case "series-part": openPart(Number(id)); break;
    case "series-close": $("#series-dialog").close(); break;
    case "finish-open": await openFinish(id); break;
    case "archive-follow": await openFinish(archived.entry.id, "follow"); break;
    case "archive-look": await openFinish(archived.entry.id, "look"); break;
    case "section-fold": foldGroup(id); break;
    case "section-new": openSectionBox(); break;
    case "section-edit": openSectionBox(Number(id)); break;
    case "section-up": await moveSection(true); break;
    case "section-down": await moveSection(false); break;
    case "section-delete": await deleteSection(); break;
    case "section-cancel": $("#section-dialog").close(); break;
    case "label-new": openLabelBox(null, !!el.closest("#quest-form")); break;
    case "label-edit": openLabelBox(labelOf(Number(id))); break;
    case "label-cancel": $("#label-dialog").close(); break;
    case "label-delete": await deleteLabel(); break;
    case "export": await exportFile(id === "all"); break;
    case "save-css": await saveOwnCss(); break;
    case "css-guides":   // popup: guide for people (in German too) / prompt for an AI
      $("#css-guides a").href = LANG === "de" ? "/custom-css.de.html" : "/custom-css.html";
      $("#css-guides").showModal();
      break;
    case "close-css-guides": $("#css-guides").close(); break;   // the guide link: it still opens its page
    case "copy-css-guide":   // the guide (static/custom-css.md) with a ready prompt, to paste into an AI chat
      $("#css-guides").close();
      try {
        await navigator.clipboard.writeText(await (await fetch("/custom-css.md")).text());
        toast(t("settings.css_ai_copied"));
      } catch {   // the clipboard needs HTTPS (or localhost) and permission: show the file instead
        open("/custom-css.md", "_blank");
      }
      break;
    case "edit": openQuestForm(byId(S.quests, id)); break;
    case "plan-habit": openQuestForm(null, byId(S.quests, editId)); break;
    case "open-project": projectOpen = Number(id); drawQuests(); scrollTo(0, 0); break;
    case "close-project": projectOpen = null; drawQuests(); break;
    case "new-task": openQuestForm(null, null, projectOpen); break;
    case "new-work": openQuestForm(null, null, null, byId(S.quests, projectOpen)); break;
    case "close-dialog": dialog.close(); break;
    case "multi-take": takeMulti(); break;
    case "multi-skip": $("#multi-offer").hidden = true; break;
    case "check": {
      // An open checklist: ask before ticking everything at once.
      const q = byId(S.quests, id);
      const done = listDone(q), total = q.checklist.length;
      if (!q.done && done < total && !(await ask(t("confirm.check_all", { done, total }), { level: "info" }))) break;
      await checkQuest(id, el);
      break;
    }
    case "tap": await run(`/api/quests/${id}/tap`, {}, byId(S.quests, id).bad ? null : el); break;
    case "untap": await run(`/api/quests/${id}/tap`, { undo: true }); break;
    case "checklist": checklistId = Number(id); drawChecklist(); showSheet($("#checklist-dialog")); break;
    case "close-checklist": $("#checklist-dialog").close(); break;
    case "note": openNote(byId(S.quests, Number(id))); break;
    case "close-note": $("#note-dialog").close(); break;
    case "encounter": openEncounter(); break;
    case "festival": openFestival(); break;
    case "festival-answer": await answerFestival(id); break;
    case "encounter-answer": await answerEncounter(id, el.dataset.item ? { item: el.dataset.item } : {}); break;
    case "encounter-fight": EncounterFight.start(); break;
    case "encounter-hit": await EncounterFight.hit(); break;
    case "close-encounter": $("#encounter-dialog").close(); break;
    case "dev-encounter": await run("/api/dev/encounter", { item: $("#dev-encounter").value }); break;
    case "search": openSearch(); break;
    case "note-link": await openNoteLink(id); break;
    case "note-link-pick": pickNoteLink(); break;
    case "note-link-set": setNoteLink(id); break;
    case "search-go": await goToQuest(id); break;
    case "close-search": $("#search-dialog").close(); break;
    case "week": await openWeek(); break;
    case "close-week": $("#week-dialog").close(); break;
    case "archive-open": await openArchived(id); break;
    case "archive-copy": copyArchived(); break;
    case "archive-purge": await purgeArchived(); break;
    case "archive-show": archiveFilter(id, AR.words); break;
    case "archive-more": await loadArchive(true); break;
    case "archive-to-trash": await moveArchived("trash"); break;
    case "trash-to-archive": await moveArchived("archive"); break;
    case "trash-open": await openTrash(); break;
    case "trash-entry": await openArchived(id, "trash"); break;
    case "trash-more": await loadTrash(true); break;
    case "trash-empty": await emptyTrash(); break;
    case "close-trash": $("#trash-dialog").close(); break;
    case "close-archive": $("#archive-dialog").close(); break;
    case "changes": openChanges(); break;
    case "signup-show": showSignup(true); break;
    case "signup-back": showSignup(false); break;
    case "app-changes": showChanges(t("version.app_title"), appEntries(APP.changes)); break;
    case "app-about": tellApp({ type: "app-about" }); break;
    case "app-notifications": tellApp({ type: "app-notifications" }); break;   // the app opens Android's channel screen
    // "App" group in ⚙: the app opens Android's page for that permission, or asks the launcher to place the widget.
    case "settings-group": openSettingsGroup(el.dataset.kind); break;
    case "settings-line": toggleSettingsLine(id); break;
    case "settings-back": settingsBack(); break;
    case "help-hit": openHelpHit(Number(id)); break;
    case "help-back": helpBack(); break;
    case "help-go": helpGo(el.dataset.kind); break;   // a jump from the help page
    case "app-permission": tellApp({ type: "app-permission", which: el.dataset.kind }); break;
    case "app-accounts": tellApp({ type: "app-accounts" }); break;
    case "app-widget": tellApp({ type: "app-widget", key: el.dataset.kind }); break;
    // "folder": the app opens Android's folder picker and backs up at once; "off": it forgets the folder (files stay).
    case "app-backup": tellApp({ type: "app-backup", do: el.dataset.kind }); break;
    case "legal": openLegal(el.dataset.kind); break;
    case "md": mdTool(questForm.note, el.dataset.md); break;
    case "item-check": await run(`/api/checklist/${id}/check`, { done: !el.closest(".done") }, el.closest(".done") ? null : el); drawChecklist(); break;
    case "checklist-add": addFormItem(); break;
    case "pick-start": $("#list-menu").close(); startPicking(el.dataset.list); break;
    case "pick": togglePick(el); break;
    case "pick-all": pickAll(); break;
    case "pick-end": endPicking(); break;
    case "pick-do": await pickAction(el.dataset.pick); break;
    case "pick-label": await pickLabel(el); break;
    case "pick-close": $("#pick-dialog").close(); break;
    case "copy-text": $("#list-menu").close(); openCopyText(); break;
    case "archive-text": copyArchivedText(); break;
    case "copy-now": await copyText(); break;
    case "copy-share": shareText(); break;
    case "copy-close": $("#copy-dialog").close(); break;
    case "list-sort": openListMenu(el, "sort"); break;
    case "list-filter": openListMenu(el, "filter"); break;
    case "list-sort-pick": {   // another order, or the same one again: turned round
      const v = listView(listMenu.name);
      setListView(listMenu.name, { ...v, sort: el.dataset.sort, rev: el.dataset.sort === v.sort && !v.rev });
      break;
    }
    case "form-line": tapFormLine(id); break;
    case "form-step": stepField(questForm[id], Number(el.dataset.by)); break;
    case "field-clear": questForm[id].value = ""; updateForm(); break;
    case "multi-switch": switchMulti(); break;
    case "md-more": drawMdMore(true); break;
    case "list-reset": setListView(listMenu.name, { ...listView(listMenu.name), stars: [1, 2, 3], today: false, only: [], labels: [] }); break;
    case "course-load": await loadCourse(); break;
    case "course-paste": pasteCourse(); break;
    case "course-clear": clearCourse(); break;
    case "course-all": course.lessons.forEach((l) => (l.on = !!el.dataset.on)); drawCourse(); break;
    case "checklist-remove": formItems.splice(Number(id), 1); drawChecklistEdit(); break;
    case "duplicate-quest": {   // unsaved changes ask first: save them (and copy them), or copy what is saved
      const q = byId(S.quests, editId);
      if (!isDirty(questForm)) { startCopy(q); break; }
      const typed = { fields: fieldValues(questForm), items: formItems.map(({ text }) => ({ text })) };
      const answer = await askUnsaved([questTitle(q)]);
      if (answer === "discard") startCopy(q);
      else if (answer === "save" && await saveQuest()) startCopy(q, typed);
      break;
    }
    case "let-go": {   // on the card (its own id) or in the edit form
      const q = byId(S.quests, el.dataset.id ? id : editId);
      if (q) await letGo(q);
      break;
    }
    case "idea-new": openIdeaForm(null, Number(id) || null); break;
    case "idea-edit": openIdeaForm(byId(S.ideas, id)); break;
    case "idea-note": openNote(byId(S.ideas, id)); break;
    case "idea-plan": await planFrom(id); break;
    case "plan-as": await planAs(id); break;
    case "to-idea": await questToIdea(); break;
    case "item-quest": takeItem(id); break;
    case "raid-open": savePref("raid_open", !prefs.raid_open); drawQuests(); break;
    case "siege-check": {   // a second tap goes back to the next milestone
      const [project, day] = id.split("/");
      siegePick = siegePick?.day === day && siegePick.project === Number(project) ? null : { project: Number(project), day };
      drawQuests();
      break;
    }
    case "working": await toggleWorking(id); break;
    case "form-working": await toggleWorking(editId); break;
    case "split": await openSplit(); break;
    case "split-close": $("#split-dialog").close(); break;
    case "split-star": split.big = 1 - split.big; drawSplit(); break;
    case "split-item": moveSplitItem(Number(id)); break;
    case "search-idea": await goToIdea(Number(id)); break;
    case "archive-quest":
    case "delete-quest": {   // the two buttons in the edit form
      // A project takes its tasks and its daily with it: that deserves its own question.
      const what = el.dataset.action === "archive-quest" ? "archive" : "delete";
      if (ideaId) { await removeIdea(what); break; }
      const ideas = ideasOf(Number(editId)).length;
      if (ideas) {
        const answer = await askIdeas(what, byId(S.quests, editId), ideas);
        if (answer && await run(`/api/quests/${editId}/${what}`, { ideas: answer })) dialog.close();
        break;
      }
      if ((!prefs.confirm_delete || await ask(removeQuestion(what, byId(S.quests, editId)))) && await run(`/api/quests/${editId}/${what}`)) dialog.close();
      break;
    }
    case "close-day": await closeDay(); break;
    case "close-day-off": toast(el.title); break;
    case "account": openAccount(); break;
    case "account-settings": openAccountSettings(); break;
    case "switch-account": $("#account-dialog").close(); tellApp({ type: "app-accounts" }); break;
    case "view-menu": openListMenu(el, "view"); break;
    case "view-move": viewMove(el.dataset.list, Number(el.dataset.by)); break;
    case "view-open": await openViewMenu(); break;
    case "battle": Battle.open(); break;
    case "practice": Battle.practice(); break;
    case "tour-again": savePref("tour", []); openTab("quests"); break;   // every page explains itself again
    case "select-item": selectedItem = id; drawHero(); break;   // a stack: "w" + id of a worn piece, "s" + item key
    case "select-badge": selectedBadge = id; drawHero(); break;
    case "share-badge": {   // the app draws the picture itself (its own copy of the seals) and opens Android's share sheet
      const b = S.achievements.earned.find((e) => e.key === selectedBadge);
      if (b) tellApp({ type: "share-badge", key: b.key, step: b.step, tier: b.tier, day: b.day });
      break;
    }
    case "equip": await run(`/api/items/${id}/equip`, { on: !byId(S.inventory, id).equipped }); break;
    case "use": selectedItem = null; await run(`/api/items/${id}/use`); break;
    case "sell": case "sell-rest": {
      // Selling the last piece of a kind asks first: it is gone then (the logbook keeps the find).
      const last = el.dataset.action === "sell" && S.inventory.filter((x) => x.item === id).length === 1;
      if (last && !await ask(t("item.sell_last", { item: id, gold: itemDef(id).sell }), { level: "danger" })) break;
      await run(`/api/items/${id}/sell`, { all: el.dataset.action === "sell-rest" });
      break;
    }
    case "shop-buy": if (await run(`/api/shop/${id}/buy`)) toast(t("shop.bought")); break;
    case "reward-buy": if (await run(`/api/rewards/${id}/buy`)) toast(t("shop.treat")); break;
    case "reward-edit": openReward(byId(S.rewards, Number(id))); break;
    case "reward-note": { const r = byId(S.rewards, Number(id)); showNote(r.title, r.note); break; }
    case "reward-cancel": $("#reward-dialog").close(); break;
    case "reward-delete": await deleteReward(); break;
    case "reward-goal": await run(`/api/rewards/${id}/goal`); break;
    case "pause-remove": {
      const [from, to] = id.split("/");
      await run("/api/pauses", { from, to, on: false });
      break;
    }
    case "pause-today": if (await ask(t("confirm.pause_today"))) await run("/api/pauses", { from: S.today, on: true }); break;
    case "pet-tap": if (el.closest(".stage")) petTalks(); petTap(el); break;   // in this order: talking wakes it up at night
    case "stage-hush": stageSay(null); break;   // the pet's bubble, tapped away
    case "stage-skip": skipStage(); break;
    case "feed": await feedPet(); break;
    case "hatch": tapEgg(); break;
    case "lucky": tapLucky(el); break;
    case "server-banner": openTab("settings"); openSettingsGroup("server"); break;
    case "copy-scene": endCopyScene(); break;
    case "outage-day": pickOutageDay(el); break;
    case "outage-mark": await markOutageDays(); break;
    case "boss-story": openBossStory(id); break;
    case "pet-name": {
      const name = await ask(t("prompt.pet_name"), { level: "info", value: petName(S.pet) });
      if (name) await run("/api/pet/name", { name });
      break;
    }
    case "dev-enable":
      if (await ask(t("confirm.dev_enable"), { level: "danger" })) await run("/api/dev/enable");
      break;
    case "dev": await run(`/api/dev/${id}`, { step: el.dataset.step, item: $("#dev-item").value }); break;
    case "dev-jump": await run("/api/dev/time", { step: "at:" + $("#dev-jump").value }); break;
    case "account-password": {
      const name = byId(S.accounts, id).name;
      const password = await ask(t("prompt.new_password", { name }), { level: "info", value: "", maxLength: 256 });
      const confirm = password && await adminPassword();
      if (confirm && await run(`/api/accounts/${id}/password`, { password, ...confirm })) toast(t("settings.password_changed"));
      break;
    }
    case "account-totp-off": {
      const confirm = await adminPassword(t("prompt.totp_admin_off", { name: byId(S.accounts, id).name }), "danger");
      if (confirm && await run(`/api/accounts/${id}/totp/delete`, confirm)) toast(t("settings.totp_off_done"));
      break;
    }
    case "totp-cancel": totpSetup = null; draw(); break;
    case "totp-codes-done": totpCodes = null; draw(); break;
    case "totp-copy":
      try {
        await navigator.clipboard.writeText(totpCodes.join("\n"));
        toast(t("settings.totp_copied"));
      } catch { toast(t("settings.totp_copy_failed"), "error"); }
      break;
    case "totp-recovery": case "totp-off": {
      const form = $("#totp-form");
      if (!form.reportValidity()) break;
      const action = el.dataset.action;
      if (action === "totp-off" && !(await ask(t("confirm.totp_off"), { level: "danger" }))) break;
      const r = await run(action === "totp-off" ? "/api/totp/delete" : "/api/totp/recovery",
        { password: form.password.value, code: form.code.value });
      if (r && r.recovery) { totpCodes = r.recovery; draw(); }
      if (r && action === "totp-off") toast(t("settings.totp_off_done"));
      break;
    }
    case "login-recovery": showCodeStep(true, true); break;
    case "login-code-back":   // another name, or a typo in the password: back to both fields
      showCodeStep(false);
      $("#login-form").password.value = "";
      $("#login-form").password.focus();
      break;
    case "account-delete": {   // one popup: the warning and the admin's password together
      const confirm = await adminPassword(t("confirm.delete_account", { name: byId(S.accounts, id).name }), "danger");
      if (confirm) await run(`/api/accounts/${id}/delete`, confirm);
      break;
    }
    case "dev-reset":
      if (await ask(t("confirm.dev_reset"), { level: "danger" })) await run("/api/dev/reset");
      break;
    case "session-rename": {
      const s = byId(devices, id);
      const name = await ask(t("prompt.session_name", { device: s.device || t("settings.session_unknown") }),
        { level: "info", value: s.name || s.device, maxLength: 40 });   // 40 = sessions.NAME_MAX
      // Empty = no own name: the guessed one shows again (the server stores NULL).
      if (name !== null && await run(`/api/sessions/${id}/name`, { name })) loadSessions();
      break;
    }
    case "session-end": {
      const s = byId(devices, id);
      if (await ask(t("confirm.session_end", { device: s.name || s.device || t("settings.session_unknown") }))) {
        if (await run(`/api/sessions/${id}/delete`)) loadSessions();
      }
      break;
    }
    case "calendar-delete":
      if (await ask(t("confirm.cal_delete"), { level: "danger" })) await run("/api/calendar-link/delete");
      break;
    case "calendar-copy":
      try {
        await navigator.clipboard.writeText($("#calendar-dialog .cal-link").textContent);
        toast(t("settings.cal_copied"));
      } catch {   // no permission, or plain http: the link gets marked, ready to copy by hand
        getSelection().selectAllChildren($("#calendar-dialog .cal-link"));
        toast(t("settings.cal_copy_failed"), "error");
      }
      break;
    case "ha-token-delete":
      if (await ask(t("confirm.ha_token_delete"), { level: "danger" })) await run("/api/ha-token/delete");
      break;
    case "logout":
      $("#account-dialog").close();
      if (!(await leaveDrafts(null))) break;
      await forgetStored();   // first: the POST below may never get an answer
      await api("/api/logout", {});
      showLogin();
      break;
    case "rail": savePref("rail", !prefs.rail); break;   // fold/unfold the sidebar, remembered in the account
    case "stats-topic": openStatsTopic(id); break;
    case "stats-back": statsBack(); break;
    case "activity-year": showActivityYear(id); break;
    case "picture-year": showPictureYear(el.dataset.kind, id); break;
    case "pet-fact": nextFact(); break;
    case "review-period": reviewPeriod = id; drawStats(); break;
    case "all-dailies": allDailies = !allDailies; drawStats(); break;
    case "quest-stats": await openQuestStats(id); break;
    case "logbook": logbookOpen = id; drawStats(); break;
    case "mood-yesterday": await askYesterday(); break;
    case "suggestion": await run("/api/suggestion", { kind: el.dataset.kind, action: id }); break;
    case "plan-pause": openTab("settings"); openSettingsGroup("game", "pause"); break;
    case "phase-info": phaseInfo(); break;
    case "mood-log": await switchMoodLog(el); break;
    case "suggest": await run("/api/settings", { suggest: { [el.dataset.kind]: el.checked } }); break;
    case "mood-delete": await deleteMoods(); break;
    case "language":
      // Fixed texts are swapped by setLanguage(); the rest is drawn again in the new language.
      setLanguage(el.value);
      if (settingsQuery) openSettingsGroup("time");   // the search word belongs to the old language
      helpHome();
      buildRhythmButtons();
      draw();
      // Also save it in the account. No reload needed, the page already shows the new language.
      api("/api/settings", { language: el.value }).catch((err) => toast(err.message, "error"));
      break;
  }
});

// ------------------------------------------------------------------ Start
applyPrefs();
translatePage();
buildRhythmButtons();
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js");
  // A new service worker took over (first visit, or after an update, whose activate empties the stored
  // answers on purpose): the page's start calls ran before it, so nothing is stored for an offline start.
  // Ask the two answers a cold start needs once more, through the new worker, which stores them.
  // Nothing is drawn. The state only when logged in (logged out, the worker empties the store anyway).
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    fetch("/api/logged-in").then((r) => r.json())
      .then((r) => r.logged_in && fetch("/api/state"))
      .catch(() => { /* offline: stored on the next start */ });
  });
}
// "toggle" doesn't bubble up, so it is caught on the way down (true = capture).
document.addEventListener("toggle", (e) => { if (e.target.classList?.contains("done-fold")) doneOpen = e.target.open; }, true);
document.addEventListener("visibilitychange", () => { if (!document.hidden && S) load().catch(() => {}); });
globalThis.addEventListener("online", () => { if (S) load().catch(() => {}); });   // back online: live state, the bar goes

const start = () => api("/api/logged-in").then((r) => {
  $("#login-version").textContent = versionName(r.version);
  legalShown = r.legal || [];
  signupOpen = r.signup === true;
  sourceUrl = typeof r.source === "string" && /^https?:\/\//.test(r.source) ? r.source : "";
  $("#login-license").innerHTML = licenseNote();
  openLegalFromLink();   // opened with /#imprint or /#privacy
  pendingJump = readJump();   // opened with /#go=…: after the login (or right after load())
  return r.logged_in ? load() : showLogin();
}).catch((e) => {
  if (!startFailed) toast(e.lost ? t("error.server_unreachable") : e.message, "error");
  startFailed = true;
  if (e.lost && !APP) setTimeout(start, 5000);   // nothing to show yet: until the server is there (the app has its own card)
});
let startFailed = false;   // say it once
start();
