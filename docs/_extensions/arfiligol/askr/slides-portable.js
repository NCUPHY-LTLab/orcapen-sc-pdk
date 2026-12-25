/*
 * Runtime for an exported, single-file Askr presentation.
 * The build step embeds the two Quarto documents and the native Reveal notes
 * shell in JSON script elements. What both languages repeat (fonts, MathJax, the
 * theme, the deck's scripts) is stored once: a document is a list of its own text
 * and indexes into that shared list. This code uses a DOM bootstrap, not edits to
 * compiled scripts or CSS strings.
 */
(() => {
  const embedded = (id) => JSON.parse(document.getElementById(id).textContent);
  const shared = embedded("askr-slides-shared-content");
  const documents = embedded("askr-slides-locale-documents");
  const deckDocument = (locale) =>
    documents[locale].map((part) => (typeof part === "number" ? shared[part] : part)).join("");
  const printQuery = new URLSearchParams(location.search);
  if (printQuery.has("print-pdf")) {
    const locale = printQuery.get("locale");
    if (documents[locale]) {
      addEventListener("DOMContentLoaded", () => {
        document.open();
        document.write(deckDocument(locale));
        document.close();
      }, { once: true });
      return;
    }
  }
  const shell = embedded("askr-slides-speaker-shell");
  const host = document.getElementById("askr-slides-audience");
  const deckId = document.documentElement.dataset.askrSlidesDeckId;
  const locales = Object.keys(documents);
  // The packager writes the author's first-open look on the root element. It
  // only seeds the session; later choices are read back from the audience.
  const startingValue = (name, allowed, fallback) => {
    const value = document.documentElement.dataset[name];
    return allowed.includes(value) ? value : fallback;
  };

  const session = {
    deckId,
    locale: locales.includes(document.documentElement.lang) ? document.documentElement.lang : locales[0],
    palette: startingValue("askrStartingPalette", ["spring-glass", "tech-slate", "nordic-calm", "coffee-terminal"], "spring-glass"),
    mode: startingValue("askrStartingMode", ["light", "dark"], "light"),
    audience: null,
    presenter: null,
    currentFrame: null,
    upcomingFrame: null,
    registry: null,
    timerStartedAt: Date.now(),
    layout: "default",
    generation: 0,
    contextKey: Object.freeze({})
  };
  window.askrPortablePrintUrl = (locale, palette, mode) => {
    const url = new URL(location.href);
    url.search = "";
    url.hash = "";
    url.searchParams.set("locale", locale);
    url.searchParams.set("theme", palette);
    url.searchParams.set("mode", mode);
    url.searchParams.set("print-pdf", "");
    url.searchParams.set("showNotes", "false");
    return url;
  };

  // The audience document holds the viewer's current choice. Read it before
  // building any deck so a later reload never falls back to the author default.
  const adoptAudienceTheme = () => {
    try {
      const root = session.audience?.contentDocument?.documentElement;
      if (root?.dataset.askrPalette) session.palette = root.dataset.askrPalette;
      if (root?.dataset.askrTheme) session.mode = root.dataset.askrTheme;
    } catch { /* A closed or navigating frame keeps the last known choice. */ }
  };

  const parseDeck = (locale, role, slideId = "") => {
    adoptAudienceTheme();
    const doc = new DOMParser().parseFromString(deckDocument(locale), "text/html");
    const root = doc.documentElement;
    root.dataset.askrSlidesStandalone = "true";
    root.dataset.askrSlidesDeckId = deckId;
    root.dataset.askrSlidesRole = role;
    if (role !== "audience") root.dataset.askrSlidesReceiver = "true";
    root.dataset.askrPalette = session.palette;
    root.dataset.askrTheme = session.mode;
    if (slideId) root.dataset.askrSlideId = slideId;

    const bootstrap = doc.createElement("script");
    bootstrap.textContent = `window.askrSlidesBootstrap = Object.freeze({
      version: 1,
      kind: "standalone",
      role: ${JSON.stringify(role)},
      deckId: ${JSON.stringify(deckId)},
      locale: ${JSON.stringify(locale)},
      locales: ${JSON.stringify(locales)},
      palette: ${JSON.stringify(session.palette)},
      mode: ${JSON.stringify(session.mode)},
      slideId: ${JSON.stringify(slideId)},
      contextKey: parent.__askrPortableContextKey,
      requestPresenter: () => parent.askrPortableOpenPresenter(window),
      switchLocale: (locale) => parent.askrPortableSwitchLocale(window, locale),
      setMemoWarning: (popup, needed) => parent.askrPortableSetMemoWarning(window, popup, needed)
    });`;
    doc.head.prepend(bootstrap);
    return `<!doctype html>\n${root.outerHTML}`;
  };

  const writeIntoBlankFrame = (frame, html) => {
    const target = frame.contentDocument;
    target.open();
    target.write(html);
    target.close();
  };
  const writeAfterFrameNavigation = (frame, html, stillCurrent) => new Promise(resolve => {
    // Leave the event task of the previous audience document before loading its replacement.
    window.setTimeout(() => {
      if (!frame.isConnected || !stillCurrent()) return resolve(false);
      writeIntoBlankFrame(frame, html);
      resolve(true);
    }, 0);
  });

  const activeId = (win) => win.Reveal?.getCurrentSlide?.()?.id || "";
  const waitForReveal = (frame) => new Promise(resolve => {
    const deadline = Date.now() + 12000;
    const check = () => {
      if (!frame.isConnected || Date.now() >= deadline) return resolve(false);
      if (frame.contentWindow?.Reveal?.isReady?.()) resolve(true);
      else window.setTimeout(check, 40);
    };
    check();
  });

  const updateSpeakerNotes = (popup, slide) => {
    const notesPanel = popup.document.querySelector(".speaker-controls-notes");
    const notesValue = notesPanel?.querySelector(".value");
    if (!slide || !notesValue) return;
    const fragmentNotes = slide.querySelector(".current-fragment aside.notes");
    const blocks = fragmentNotes ? [fragmentNotes] : slide.querySelectorAll(":scope > aside.notes");
    const content = Array.from(blocks, note => note.innerHTML).join("\n");
    notesValue.innerHTML = content;
    notesPanel.classList.toggle("hidden", !content.trim());
  };

  const setupSpeakerShell = (popup) => {
    const doc = popup.document;
    const layout = doc.querySelector(".speaker-layout-dropdown");
    const layoutLabel = doc.querySelector(".speaker-layout-label");
    if (layout && !layout.dataset.askrBound) {
      layout.dataset.askrBound = "true";
      for (const [value, label] of [["default", "Default"], ["wide", "Wide"], ["tall", "Tall"], ["notes-only", "Notes only"]]) {
        const option = doc.createElement("option");
        option.value = value;
        option.textContent = label;
        layout.append(option);
      }
      layout.value = session.layout;
      const applyLayout = () => {
        session.layout = layout.value;
        doc.body.dataset.speakerLayout = layout.value;
        if (layoutLabel) layoutLabel.textContent = `Layout: ${layout.selectedOptions[0]?.textContent || "Default"}`;
      };
      layout.addEventListener("change", applyLayout);
      applyLayout();
    }

    const time = doc.querySelector(".speaker-controls-time");
    if (time && !time.dataset.askrBound) {
      time.dataset.askrBound = "true";
      const pad = value => String(value).padStart(2, "0");
      const updateTime = () => {
        const elapsed = Math.max(0, Math.floor((Date.now() - session.timerStartedAt) / 1000));
        const hours = time.querySelector(".hours-value");
        const minutes = time.querySelector(".minutes-value");
        const seconds = time.querySelector(".seconds-value");
        const clock = time.querySelector(".clock-value");
        if (hours) hours.textContent = pad(Math.floor(elapsed / 3600));
        if (minutes) minutes.textContent = `:${pad(Math.floor(elapsed / 60) % 60)}`;
        if (seconds) seconds.textContent = `:${pad(elapsed % 60)}`;
        if (clock) clock.textContent = new Date().toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
      };
      time.addEventListener("click", () => { session.timerStartedAt = Date.now(); updateTime(); });
      updateTime();
      popup.setInterval(updateTime, 1000);
    }
  };

  const frameDocument = (win, locale, slideId, role) => {
    const frame = win.document.createElement("iframe");
    frame.title = role === "audience" ? "Presentation" : role === "current" ? "Current slide" : "Upcoming slide";
    frame.allowFullscreen = true;
    return { frame, html: parseDeck(locale, role, slideId) };
  };

  const moveToId = (win, id, fragmentIndex) => {
    if (!id) return;
    const slide = win.document.getElementById(id);
    if (!slide) return;
    const { h, v = 0 } = win.Reveal.getIndices(slide);
    win.Reveal.slide(h, v, fragmentIndex);
    win.Reveal.layout();
  };

  const presenterNavigationActions = new Map([
    ["ArrowLeft", "left"], ["ArrowUp", "up"], ["ArrowRight", "right"], ["ArrowDown", "down"],
    ["PageUp", "prev"], ["PageDown", "next"], ["Home", "first"], ["End", "last"], [" ", "space"]
  ]);
  const presenterKeyboardControls = "input, textarea, select, button, a[href], summary, [contenteditable]:not([contenteditable='false']), [role='textbox'], [role='slider'], .js-plotly-plot";
  const navigateAudience = (reveal, action, config) => {
    if (action === "first") return reveal.slide(0);
    if (action === "last") return reveal.slide(reveal.getHorizontalSlides().length - 1);
    if (action === "space") {
      if (reveal.isOverview()) reveal.toggleOverview(false);
      return reveal.next();
    }
    const linear = config.navigationMode === "linear" || !reveal.hasHorizontalSlides() || !reveal.hasVerticalSlides();
    // Match Reveal 5.1's arrow routing without testing keyboard focus in the audience document.
    if (!reveal.isOverview() && linear) {
      if (action === "up") return reveal.prev();
      if (action === "down") return reveal.next();
      if (action === "left") return config.rtl ? reveal.next() : reveal.prev();
      if (action === "right") return config.rtl ? reveal.prev() : reveal.next();
    }
    reveal[action]();
  };
  const livePresenterRegistry = () => {
    const registry = session.registry;
    if (!registry || registry.audience !== session.audience ||
        registry.popup !== session.presenter || registry.popup.closed) return null;
    return registry;
  };

  const onPresenterNavigation = (event) => {
    const action = presenterNavigationActions.get(event.key);
    if (!action || !event.isTrusted || event.defaultPrevented || event.isComposing ||
        event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const registry = livePresenterRegistry();
    if (!registry) return;
    const source = event.currentTarget;
    const shell = registry.popup.document;
    if (source !== shell && ![registry.current, registry.upcoming].some(
      frame => frame.isConnected && frame.contentDocument === source
    )) return;
    const audience = registry.audience.contentWindow;
    if (event.composedPath().some(node => node.matches?.(presenterKeyboardControls)) ||
        [source, shell, audience.document].some(doc => doc.querySelector("dialog[open]"))) return;
    const reveal = audience.Reveal;
    if (!reveal?.isReady?.()) return;
    const config = reveal.getConfig();
    if (config.keyboard === false) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    if (!reveal.isPaused()) navigateAudience(reveal, action, config);
  };

  const onPresenterOverviewSelection = (event) => {
    if (!event.isTrusted || event.defaultPrevented || event.button !== 0) return;
    const registry = livePresenterRegistry();
    if (!registry || !registry.current.isConnected || event.currentTarget !== registry.current.contentDocument) return;
    const preview = registry.current.contentWindow.Reveal;
    if (!preview?.isOverview?.()) return;
    const slide = event.target.closest?.("section");
    if (!slide?.id || slide.classList.contains("disabled") || !preview.getSlides().includes(slide)) return;
    const audience = registry.audience.contentWindow;
    if (!audience.Reveal?.isReady?.() || !audience.document.getElementById(slide.id)) return;
    // Send only the thumbnail selection. Audience updates already mirror back to both previews.
    event.preventDefault();
    event.stopImmediatePropagation();
    preview.toggleOverview(false);
    moveToId(audience, slide.id);
  };

  const writeAudience = async (locale, slideId = "") => {
    const { frame, html } = frameDocument(window, locale, slideId, "audience");
    host.replaceChildren(frame);
    session.audience = frame;
    const generation = ++session.generation;
    const isCurrentAudience = () => session.audience === frame && session.generation === generation;
    const written = await writeAfterFrameNavigation(frame, html, isCurrentAudience);
    if (!written || !await waitForReveal(frame) || !isCurrentAudience()) return;
    moveToId(frame.contentWindow, slideId);
    if (session.presenter && !session.presenter.closed) refreshPresenter();
  };

  // Sandboxed viewers (an artifact gallery) refuse pop-ups: window.open returns
  // null or throws. The deck stays usable and says why Presenter View is absent.
  const showPresenterNotice = (audienceWindow) => {
    const doc = audienceWindow.document;
    let dialog = doc.getElementById("askr-slides-presenter-notice");
    if (!dialog) {
      const style = doc.createElement("style");
      style.id = "askr-slides-presenter-notice-style";
      style.textContent = `
        #askr-slides-presenter-notice { box-sizing: border-box; width: min(32rem, calc(100vw - 2rem)); max-width: none; padding: 0;
          color: var(--askr-slide-text, #202522); background: var(--askr-slide-bg, #fff);
          border: 1px solid var(--askr-slide-line, rgba(80, 110, 90, .22)); border-radius: 1rem;
          box-shadow: 0 1.5rem 5rem rgba(0, 0, 0, .28);
          font-family: "Helvetica Neue", Arial, "PingFang TC", "Noto Sans TC", "Microsoft JhengHei", sans-serif; }
        #askr-slides-presenter-notice .askr-notice-head { display: flex; align-items: center; justify-content: space-between; gap: .75rem;
          padding: .65rem 1.25rem; border-bottom: 1px solid var(--askr-slide-line, rgba(80, 110, 90, .22)); }
        #askr-slides-presenter-notice h2 { margin: 0; font-size: 1.25rem; line-height: 1.25; color: inherit; }
        #askr-slides-presenter-notice .askr-notice-body { padding: .35rem 1.25rem 1rem; }
        #askr-slides-presenter-notice p { margin: .7rem 0 0; line-height: 1.55; font-size: .95rem; }
        #askr-slides-presenter-notice .askr-notice-close { flex: none; min-width: 2.5rem; min-height: 2.5rem; display: grid; place-items: center;
          border: 1px solid var(--askr-slide-line, rgba(80, 110, 90, .22)); border-radius: .65rem; color: inherit; background: transparent; font: inherit; cursor: pointer; }
        #askr-slides-presenter-notice .askr-notice-close:focus-visible { outline: 3px solid var(--askr-slide-accent-ink, currentColor); outline-offset: 3px; }`;
      doc.head.append(style);
      dialog = doc.createElement("dialog");
      dialog.id = "askr-slides-presenter-notice";
      dialog.setAttribute("aria-labelledby", "askr-slides-presenter-notice-title");
      dialog.innerHTML = `
        <header class="askr-notice-head">
          <h2 id="askr-slides-presenter-notice-title">Presenter View is not available here</h2>
          <button class="askr-notice-close" type="button" aria-label="Close">OK</button>
        </header>
        <div class="askr-notice-body">
          <p lang="en">This viewer does not allow pop-up windows. Open this file directly in a browser to use Presenter View. The presentation itself works here.</p>
          <p lang="zh-TW">此檢視器不允許彈出視窗，無法開啟講者檢視。請直接用瀏覽器開啟這個檔案以使用講者檢視。簡報本身可以正常放映。</p>
        </div>`;
      const close = dialog.querySelector(".askr-notice-close");
      close.addEventListener("click", () => dialog.close());
      dialog.addEventListener("keydown", (event) => {
        event.stopPropagation();
        if (event.key === "Escape") {
          event.preventDefault();
          dialog.close();
        }
      });
      doc.body.append(dialog);
    }
    if (!dialog.open) dialog.showModal();
    dialog.querySelector(".askr-notice-close").focus();
  };

  const createPresenterShell = () => {
    let popup = null;
    try {
      popup = window.open("about:blank", "_blank", "popup,width=1100,height=700");
    } catch { /* A sandbox without allow-popups throws; treat it like a blocked pop-up. */ }
    if (!popup) return null;
    popup.document.open();
    popup.document.write(shell);
    popup.document.close();
    return popup;
  };

  const refreshPresenter = async () => {
    const popup = session.presenter;
    const audience = session.audience?.contentWindow;
    if (!popup || popup.closed || !audience?.Reveal?.isReady?.()) return;
    const slides = audience.Reveal.getSlides();
    const current = audience.Reveal.getCurrentSlide();
    const currentIndex = slides.indexOf(current);
    const next = slides[currentIndex + 1] || current;
    const currentSlot = popup.document.querySelector("#current-slide");
    const upcomingSlot = popup.document.querySelector("#upcoming-slide");
    if (!currentSlot || !upcomingSlot) return;

    const currentFrame = frameDocument(popup, session.locale, current?.id, "current");
    const upcomingFrame = frameDocument(popup, session.locale, next?.id, "upcoming");
    currentSlot.querySelector("iframe")?.remove();
    upcomingSlot.querySelector("iframe")?.remove();
    currentSlot.append(currentFrame.frame);
    upcomingSlot.append(upcomingFrame.frame);
    session.currentFrame = currentFrame.frame;
    session.upcomingFrame = upcomingFrame.frame;
    const generation = session.generation;
    // Initialize both blank previews in the task that attached them. Deferring
    // the write can break native range dragging in a retained presenter window.
    writeIntoBlankFrame(currentFrame.frame, currentFrame.html);
    writeIntoBlankFrame(upcomingFrame.frame, upcomingFrame.html);
    const [currentReady, upcomingReady] = await Promise.all([
      waitForReveal(currentFrame.frame),
      waitForReveal(upcomingFrame.frame)
    ]);
    if (!currentReady || !upcomingReady || popup.closed || session.presenter !== popup ||
        session.currentFrame !== currentFrame.frame || session.upcomingFrame !== upcomingFrame.frame ||
        generation !== session.generation) return;
    const fragmentIndex = audience.Reveal.getIndices().f;
    moveToId(currentFrame.frame.contentWindow, current?.id, fragmentIndex);
    moveToId(upcomingFrame.frame.contentWindow, next?.id);
    const registry = Object.freeze({
      key: session.contextKey,
      audience: session.audience,
      popup,
      current: session.currentFrame,
      upcoming: session.upcomingFrame
    });
    session.registry = registry;
    const attached = audience.askrSlidesPresenterBridge?.attachPortable?.(popup, registry);
    if (!attached) return;
    for (const doc of [popup.document, registry.current.contentDocument, registry.upcoming.contentDocument]) {
      doc.addEventListener("keydown", onPresenterNavigation, true);
    }
    registry.current.contentDocument.addEventListener("click", onPresenterOverviewSelection, true);
    popup.document.getElementById("connection-status")?.remove();
    setupSpeakerShell(popup);
    updateSpeakerNotes(popup, audience.Reveal.getCurrentSlide());
    if (!audience.__askrPortableSyncBound) {
      const sync = () => {
        const activePopup = session.presenter;
        if (!activePopup || activePopup.closed || session.registry?.popup !== activePopup ||
            session.audience?.contentWindow !== audience || !session.currentFrame?.isConnected || !session.upcomingFrame?.isConnected) return;
        const slides = audience.Reveal.getSlides();
        const active = audience.Reveal.getCurrentSlide();
        const index = slides.indexOf(active);
        const next = slides[index + 1] || active;
        const copyState = (frame, sourceSlide, fragmentIndex) => {
          const dest = frame.contentWindow.Reveal;
          if (!dest?.isReady?.()) return;
          const target = frame.contentDocument.getElementById(sourceSlide?.id);
          if (!target) return;
          const position = dest.getIndices(target);
          dest.slide(position.h, position.v || 0, fragmentIndex);
        };
        const fragmentIndex = audience.Reveal.getIndices().f;
        copyState(session.currentFrame, active, fragmentIndex);
        copyState(session.upcomingFrame, next, next === active ? fragmentIndex : -1);
        updateSpeakerNotes(activePopup, active);
      };
      audience.__askrPortableSyncBound = true;
      audience.Reveal.on("slidechanged", sync);
      audience.Reveal.on("fragmentshown", sync);
      audience.Reveal.on("fragmenthidden", sync);
    }
  };

  let memoWarningPopup = null;
  const confirmMemoLeave = (event) => {
    event.preventDefault();
    event.returnValue = true;
  };
  const clearMemoWarning = () => {
    const popup = memoWarningPopup;
    if (!popup) return;
    memoWarningPopup = null;
    window.removeEventListener("beforeunload", confirmMemoLeave);
    if (!popup.closed) {
      popup.removeEventListener("beforeunload", confirmMemoLeave);
      popup.removeEventListener("pagehide", clearMemoWarning);
    }
  };
  // The outer wrapper survives language changes, unlike the audience iframe.
  const setMemoWarning = (source, popup, needed) => {
    if (!popup || popup.closed || source !== session.audience?.contentWindow || popup !== session.presenter ||
        session.registry?.audience !== session.audience || session.registry?.popup !== popup) return;
    if (!needed) return clearMemoWarning();
    if (memoWarningPopup === popup) return;
    clearMemoWarning();
    memoWarningPopup = popup;
    window.addEventListener("beforeunload", confirmMemoLeave);
    popup.addEventListener("beforeunload", confirmMemoLeave);
    popup.addEventListener("pagehide", clearMemoWarning, { once: true });
  };

  const openPresenter = (source) => {
    if (source !== session.audience?.contentWindow) return;
    if (session.presenter && !session.presenter.closed) {
      session.presenter.focus();
      return;
    }
    clearMemoWarning();
    session.presenter = createPresenterShell();
    if (!session.presenter) return showPresenterNotice(source);
    session.timerStartedAt = Date.now();
    refreshPresenter();
  };

  const switchLocale = (source, locale) => {
    if (source !== session.audience?.contentWindow || !documents[locale] || locale === session.locale) return;
    session.palette = source.document.documentElement.dataset.askrPalette || session.palette;
    session.mode = source.document.documentElement.dataset.askrTheme || session.mode;
    const id = activeId(source);
    if (session.presenter && !session.presenter.closed && session.registry) {
      source.askrSlidesPresenterBridge?.detachPortable?.(session.presenter, session.registry);
    }
    session.locale = locale;
    writeAudience(locale, id);
  };

  window.__askrPortableContextKey = session.contextKey;
  window.askrPortableOpenPresenter = openPresenter;
  window.askrPortableSwitchLocale = switchLocale;
  window.askrPortableSetMemoWarning = setMemoWarning;
  addEventListener("pagehide", () => {
    const popup = session.presenter;
    clearMemoWarning();
    if (popup && !popup.closed) popup.close();
  }, { once: true });
  writeAudience(session.locale);
})();
