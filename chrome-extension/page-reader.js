/**
 * FactSphere 2.0 — Universal Webpage Extraction Module (page-reader.js)
 *
 * Extracts readable article/webpage content, user-selected text, structured
 * metadata, and accessible YouTube metadata/transcripts on any ordinary webpage
 * where Chrome grants activeTab scripting permission.
 *
 * Privacy guarantees:
 * - Never accesses document.cookie, localStorage, sessionStorage, or auth tokens.
 * - Explicitly strips/ignores forms, inputs, password fields, hidden elements,
 *   navigation chrome, cookie banners, and ads.
 */

(function initFactSpherePageReader(root) {
  const MAX_TEXT_CHARS = 15000;
  const MAX_HEADINGS = 25;
  const MAX_PARAGRAPHS = 80;

  const IGNORED_TAGS = new Set([
    "SCRIPT",
    "STYLE",
    "NOSCRIPT",
    "IFRAME",
    "OBJECT",
    "EMBED",
    "SVG",
    "CANVAS",
    "AUDIO",
    "VIDEO",
    "NAV",
    "FOOTER",
    "ASIDE",
    "FORM",
    "INPUT",
    "TEXTAREA",
    "SELECT",
    "OPTION",
    "BUTTON",
    "DIALOG",
    "TEMPLATE",
  ]);

  const BOILERPLATE_PATTERN =
    /\b(nav|navbar|navigation|menu|sidebar|footer|header|breadcrumb|cookie|consent|gdpr|banner|advert|ad-slot|ad-container|sponsored|promo|newsletter|subscribe|social-share|share-buttons|related-posts|comments|comment-section|popup|modal|paywall|login|signin|sign-in|signup)\b/i;

  function cleanText(raw) {
    if (!raw || typeof raw !== "string") return "";
    return raw.replace(/\u00a0/g, " ").replace(/\s+/g, " ").trim();
  }

  function isElementHidden(el, win) {
    if (!el || el.nodeType !== 1) return true;
    if (el.hidden) return true;
    if (el.getAttribute && el.getAttribute("aria-hidden") === "true") return true;
    const tag = (el.tagName || "").toUpperCase();
    if (IGNORED_TAGS.has(tag)) return true;
    if (tag === "INPUT" && (el.getAttribute("type") || "").toLowerCase() === "password") {
      return true;
    }
    if (el.style) {
      const disp = (el.style.display || "").toLowerCase();
      const vis = (el.style.visibility || "").toLowerCase();
      if (disp === "none" || vis === "hidden") return true;
    }
    if (win && typeof win.getComputedStyle === "function") {
      try {
        const cs = win.getComputedStyle(el);
        if (cs && (cs.display === "none" || cs.visibility === "hidden" || cs.opacity === "0")) {
          return true;
        }
      } catch {
        // Ignore computed style errors in lightweight/mock DOM environments
      }
    }
    return false;
  }

  function looksLikeBoilerplate(el) {
    if (!el || el.nodeType !== 1) return false;
    const role = (el.getAttribute && el.getAttribute("role")) || "";
    if (/^(navigation|banner|contentinfo|complementary|search|dialog|alertdialog)$/i.test(role)) {
      return true;
    }
    const idAndClass = `${el.id || ""} ${typeof el.className === "string" ? el.className : ""}`;
    if (idAndClass.trim() && BOILERPLATE_PATTERN.test(idAndClass)) {
      // Do not discard semantic <article> or <main> even if a class contains "header" etc.
      const tag = (el.tagName || "").toUpperCase();
      if (tag !== "ARTICLE" && tag !== "MAIN") {
        return true;
      }
    }
    return false;
  }

  function getMetaContent(doc, selectors) {
    for (const sel of selectors) {
      const el = doc.querySelector(sel);
      if (el) {
        const content = cleanText(el.getAttribute("content") || el.getAttribute("datetime") || el.textContent || "");
        if (content) return content;
      }
    }
    return "";
  }

  function getSelectedText(win) {
    try {
      if (win && typeof win.getSelection === "function") {
        const sel = win.getSelection();
        return cleanText(sel ? String(sel.toString()) : "");
      }
    } catch {
      return "";
    }
    return "";
  }

  /**
   * Collect clean text from an element subtree while skipping hidden/form/boilerplate nodes.
   */
  function extractCleanNodeText(node, win) {
    if (!node) return "";
    if (node.nodeType === 3) {
      return node.nodeValue || "";
    }
    if (node.nodeType !== 1) return "";
    if (isElementHidden(node, win) || looksLikeBoilerplate(node)) {
      return "";
    }
    const parts = [];
    const children = node.childNodes || [];
    for (let i = 0; i < children.length; i += 1) {
      const childText = extractCleanNodeText(children[i], win);
      if (childText) parts.push(childText);
    }
    return cleanText(parts.join(" "));
  }

  /**
   * Detect and extract accessible YouTube video metadata and rendered/embedded transcript.
   */
  function extractYouTubeData(doc, win, href) {
    const isYouTube = /(^|\.)youtube\.com$/i.test((win && win.location && win.location.hostname) || "") ||
      /youtube\.com\/watch|youtu\.be\//i.test(href || "");
    if (!isYouTube) return null;

    const title =
      cleanText(
        (doc.querySelector("h1.ytd-watch-metadata yt-formatted-string, h1.title yt-formatted-string, ytd-watch-metadata h1") || {})
          .textContent || ""
      ) ||
      getMetaContent(doc, ['meta[property="og:title"]', 'meta[name="title"]']) ||
      cleanText(doc.title || "").replace(/\s*-\s*YouTube$/i, "");

    const channel = cleanText(
      (doc.querySelector("#channel-name a, ytd-channel-name a, link[itemprop='name']") || {})
        .textContent ||
        (doc.querySelector("link[itemprop='name']")?.getAttribute("content") || "")
    );

    const description =
      cleanText(
        (doc.querySelector("#description-inline-expander, ytd-text-inline-expander, #description .content") || {})
          .textContent || ""
      ) || getMetaContent(doc, ['meta[name="description"]', 'meta[property="og:description"]']);

    // Extract accessible transcript segments if the user opened the transcript panel
    const transcriptSegments = [];
    const segmentNodes = doc.querySelectorAll(
      "ytd-transcript-segment-renderer .segment-text, yt-formatted-string.segment-text, [data-factsphere-transcript] p, .ytd-transcript-segment-list-renderer .segment-text"
    );
    segmentNodes.forEach((seg) => {
      const text = cleanText(seg.textContent || "");
      if (text) transcriptSegments.push(text);
    });

    const transcriptText = cleanText(transcriptSegments.join(" ")).slice(0, 8000);

    return {
      isYouTube: true,
      title,
      channel,
      description: description.slice(0, 3000),
      transcriptAvailable: transcriptText.length > 0,
      transcriptText,
    };
  }

  /**
   * Detect search results pages (Google, Bing, DuckDuckGo) and extract visible result snippets.
   */
  function extractSearchResultsText(doc, win, domain) {
    const isSearchHost = /(^|\.)(google\.|bing\.com|duckduckgo\.com)/i.test(domain);
    if (!isSearchHost) return null;

    const snippets = [];
    const selectors = [
      // Google
      "div.g, div.tF2Cxc, div.MjjYud",
      // Bing
      "li.b_algo, div.b_algo",
      // DuckDuckGo
      "article[data-testid='result'], .result__body",
    ];
    const seen = new Set();
    for (const sel of selectors) {
      const items = doc.querySelectorAll(sel);
      if (!items || items.length === 0) continue;
      items.forEach((item) => {
        if (isElementHidden(item, win)) return;
        const text = extractCleanNodeText(item, win);
        if (text.length >= 35 && !seen.has(text.slice(0, 90))) {
          seen.add(text.slice(0, 90));
          snippets.push(text.slice(0, 500));
        }
      });
      if (snippets.length >= 3) break;
    }

    if (snippets.length === 0) return null;
    return snippets.slice(0, 12);
  }

  /**
   * Readability-style main container selection.
   */
  function findPrimaryContainer(doc, win) {
    const prioritySelectors = [
      "#mw-content-text .mw-parser-output",
      "#mw-content-text",
      "article[role='main']",
      "main article",
      "article",
      "main",
      "[role='main']",
      ".article-body, .article-content, .post-content, .entry-content, .story-body",
      ".feed-shared-update-v2, .update-components-text",
    ];

    let bestEl = null;
    let bestScore = 0;

    for (const sel of prioritySelectors) {
      const nodes = doc.querySelectorAll(sel);
      for (let i = 0; i < nodes.length; i += 1) {
        const el = nodes[i];
        if (isElementHidden(el, win) || looksLikeBoilerplate(el)) continue;
        const text = extractCleanNodeText(el, win);
        const len = text.length;
        if (len < 80) continue;
        const pCount = el.querySelectorAll("p").length;
        const score = len + pCount * 60;
        if (score > bestScore) {
          bestScore = score;
          bestEl = el;
        }
      }
      if (bestEl && bestScore >= 400) {
        return bestEl;
      }
    }

    // Fallback: score generic block containers by paragraph text density
    const candidates = doc.querySelectorAll("section, div");
    for (let i = 0; i < Math.min(candidates.length, 250); i += 1) {
      const el = candidates[i];
      if (isElementHidden(el, win) || looksLikeBoilerplate(el)) continue;
      const pNodes = el.querySelectorAll("p");
      if (pNodes.length < 2) continue;
      let pChars = 0;
      pNodes.forEach((p) => {
        if (!isElementHidden(p, win)) {
          pChars += cleanText(p.textContent || "").length;
        }
      });
      if (pChars > bestScore) {
        bestScore = pChars;
        bestEl = el;
      }
    }

    return bestEl || doc.body || doc.documentElement;
  }

  function extractPageData(doc = root.document, win = root) {
    if (!doc) {
      return {
        ok: false,
        error: "No accessible document available on this page.",
      };
    }

    const url = (win && win.location && win.location.href) || doc.URL || "";
    let domain = "";
    try {
      domain = new URL(url).hostname.replace(/^www\./i, "");
    } catch {
      domain = (win && win.location && win.location.hostname) || "";
    }

    const title =
      cleanText(doc.title || "") ||
      getMetaContent(doc, ['meta[property="og:title"]', 'meta[name="twitter:title"]']) ||
      domain ||
      "Untitled Page";

    const metaDescription = getMetaContent(doc, [
      'meta[name="description"]',
      'meta[property="og:description"]',
      'meta[name="twitter:description"]',
    ]);

    const publicationDate = getMetaContent(doc, [
      'meta[property="article:published_time"]',
      'meta[name="publish-date"]',
      'meta[name="pubdate"]',
      'meta[name="date"]',
      'meta[itemprop="datePublished"]',
      "time[datetime]",
    ]);

    const selectedText = getSelectedText(win).slice(0, 4000);

    // 1. Specialized YouTube extraction
    const youtube = extractYouTubeData(doc, win, url);
    if (youtube) {
      const ytParts = [
        youtube.title ? `Video Title: ${youtube.title}` : "",
        youtube.channel ? `Channel: ${youtube.channel}` : "",
        youtube.description ? `Description: ${youtube.description}` : "",
        youtube.transcriptText ? `Transcript: ${youtube.transcriptText}` : "",
      ].filter(Boolean);
      const articleText = cleanText(ytParts.join("\n\n")).slice(0, MAX_TEXT_CHARS);
      return {
        ok: articleText.length >= 20,
        contentType: "youtube",
        title: youtube.title || title,
        url,
        domain: domain || "youtube.com",
        metaDescription: youtube.description || metaDescription,
        publicationDate,
        headings: youtube.title ? [youtube.title] : [],
        paragraphs: ytParts,
        articleText,
        selectedText,
        youtube,
        wordCount: articleText ? articleText.split(/\s+/).length : 0,
        truncated: ytParts.join("\n\n").length > MAX_TEXT_CHARS,
        error:
          articleText.length >= 20
            ? ""
            : "Could not read YouTube metadata or transcript. Open the video description or transcript panel and try again.",
      };
    }

    // 2. Specialized search engine page extraction (Google / Bing / DuckDuckGo)
    const searchSnippets = extractSearchResultsText(doc, win, domain);
    if (searchSnippets && searchSnippets.length > 0) {
      const articleText = searchSnippets.join("\n\n").slice(0, MAX_TEXT_CHARS);
      return {
        ok: true,
        contentType: "search",
        title,
        url,
        domain,
        metaDescription,
        publicationDate,
        headings: [],
        paragraphs: searchSnippets,
        articleText,
        selectedText,
        youtube: null,
        wordCount: articleText.split(/\s+/).length,
        truncated: searchSnippets.join("\n\n").length > MAX_TEXT_CHARS,
        error: "",
      };
    }

    // 3. Universal Readability-style extraction for articles, blogs, Wikipedia, LinkedIn/social public posts, static pages
    const container = findPrimaryContainer(doc, win);
    const headings = [];
    const seenHeadings = new Set();
    if (container && container.querySelectorAll) {
      container.querySelectorAll("h1, h2, h3").forEach((h) => {
        if (headings.length >= MAX_HEADINGS) return;
        if (isElementHidden(h, win) || looksLikeBoilerplate(h)) return;
        const txt = cleanText(h.textContent || "");
        if (txt.length >= 3 && !seenHeadings.has(txt.toLowerCase())) {
          seenHeadings.add(txt.toLowerCase());
          headings.push(txt);
        }
      });
    }

    const paragraphs = [];
    const seenParagraphs = new Set();
    if (container && container.querySelectorAll) {
      const blockNodes = container.querySelectorAll("p, li, blockquote, [data-testid='tweetText']");
      blockNodes.forEach((node) => {
        if (paragraphs.length >= MAX_PARAGRAPHS) return;
        if (isElementHidden(node, win) || looksLikeBoilerplate(node)) return;
        // Skip elements nested inside nav/footer/form ancestors
        if (node.closest && node.closest("nav, footer, aside, form")) return;
        const txt = extractCleanNodeText(node, win);
        if (txt.length < 25) return;
        const sig = txt.slice(0, 100).toLowerCase();
        if (seenParagraphs.has(sig)) return;
        seenParagraphs.add(sig);
        paragraphs.push(txt);
      });
    }

    let rawCombined = paragraphs.join("\n\n");
    if (rawCombined.length < 80 && container) {
      rawCombined = extractCleanNodeText(container, win);
    }
    if (rawCombined.length < 40 && metaDescription) {
      rawCombined = `${title}. ${metaDescription}`;
    }

    const truncated = rawCombined.length > MAX_TEXT_CHARS;
    const articleText = rawCombined.slice(0, MAX_TEXT_CHARS).trim();

    if (articleText.length < 25) {
      return {
        ok: false,
        contentType: "webpage",
        title,
        url,
        domain,
        metaDescription,
        publicationDate,
        headings,
        paragraphs,
        articleText,
        selectedText,
        youtube: null,
        wordCount: 0,
        truncated: false,
        error:
          "Could not extract enough readable text from this page. The content may be dynamically protected, behind a login wall, or image-only. Try highlighting specific text and using right-click 'Verify with FactSphere'.",
      };
    }

    const contentType = /wikipedia\.org$/i.test(domain)
      ? "encyclopedia"
      : /(linkedin\.com|instagram\.com|x\.com|twitter\.com|reddit\.com)$/i.test(domain)
        ? "social"
        : container && (container.tagName || "").toUpperCase() === "ARTICLE"
          ? "article"
          : "webpage";

    return {
      ok: true,
      contentType,
      title,
      url,
      domain,
      metaDescription,
      publicationDate,
      headings,
      paragraphs,
      articleText,
      selectedText,
      youtube: null,
      wordCount: articleText.split(/\s+/).length,
      truncated,
      error: "",
    };
  }

  function extractSelectedText(win = root) {
    return getSelectedText(win);
  }

  const api = {
    extractPageData,
    extractSelectedText,
    extractYouTubeData,
    isElementHidden,
    looksLikeBoilerplate,
  };

  root.__FACTSPHERE_PAGE_READER__ = api;
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }

  // When executed via chrome.scripting.executeScript({ files: ["page-reader.js"] }),
  // Chrome captures the completion value of the script automatically.
  if (root.document && typeof root.window !== "undefined") {
    return extractPageData(root.document, root.window);
  }
  return api;
})(typeof globalThis !== "undefined" ? globalThis : self);
