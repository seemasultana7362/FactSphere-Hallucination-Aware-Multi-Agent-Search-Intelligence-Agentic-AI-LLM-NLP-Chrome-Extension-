/**
 * Lightweight HTML-to-DOM parser for Node.js tests of chrome-extension/page-reader.js.
 * Supports tag/id/class/attribute/descendant CSS selectors, closest(), hidden, and textContent.
 */

const VOID_TAGS = new Set([
  "area", "base", "br", "col", "embed", "hr", "img", "input",
  "link", "meta", "param", "source", "track", "wbr",
]);

class TextNode {
  constructor(value, parent) {
    this.nodeType = 3;
    this.nodeValue = value;
    this.parentNode = parent;
  }
  get textContent() {
    return this.nodeValue;
  }
}

class ElementNode {
  constructor(tagName, attrs, parent) {
    this.nodeType = 1;
    this.tagName = tagName.toUpperCase();
    this.attrs = attrs;
    this.parentNode = parent;
    this.childNodes = [];
    this.style = parseInlineStyle(attrs.style || "");
  }

  get id() {
    return this.attrs.id || "";
  }

  get className() {
    return this.attrs.class || "";
  }

  get hidden() {
    return Object.prototype.hasOwnProperty.call(this.attrs, "hidden");
  }

  getAttribute(name) {
    const key = name.toLowerCase();
    return Object.prototype.hasOwnProperty.call(this.attrs, key) ? this.attrs[key] : null;
  }

  get textContent() {
    return this.childNodes.map((c) => c.textContent).join("");
  }

  matches(selector) {
    return selector.split(",").some((part) => matchesComplex(this, part.trim()));
  }

  closest(selector) {
    let cur = this;
    while (cur && cur.nodeType === 1) {
      if (cur.matches(selector)) return cur;
      cur = cur.parentNode;
    }
    return null;
  }

  querySelectorAll(selector) {
    const found = [];
    const walk = (node) => {
      for (const child of node.childNodes) {
        if (child.nodeType === 1) {
          if (child.matches(selector)) found.push(child);
          walk(child);
        }
      }
    };
    walk(this);
    return found;
  }

  querySelector(selector) {
    return this.querySelectorAll(selector)[0] || null;
  }
}

function parseInlineStyle(str) {
  const out = {};
  for (const part of String(str).split(";")) {
    const [k, v] = part.split(":");
    if (k && v) out[k.trim().toLowerCase()] = v.trim();
  }
  return out;
}

function matchesSimple(el, simple) {
  if (!simple || el.nodeType !== 1) return false;
  let rest = simple.trim();

  // Attribute selectors [name] or [name='val'] or [name="val"]
  const attrRegex = /\[([^\]]+)\]/g;
  let m;
  while ((m = attrRegex.exec(rest)) !== null) {
    const expr = m[1];
    const eq = expr.indexOf("=");
    if (eq === -1) {
      if (el.getAttribute(expr.trim()) === null) return false;
    } else {
      const k = expr.slice(0, eq).trim();
      const v = expr.slice(eq + 1).trim().replace(/^['"]|['"]$/g, "");
      if (el.getAttribute(k) !== v) return false;
    }
  }
  rest = rest.replace(attrRegex, "");

  // Classes
  const classMatches = rest.match(/\.[A-Za-z0-9_-]+/g) || [];
  const elClasses = new Set((el.className || "").split(/\s+/).filter(Boolean));
  for (const cls of classMatches) {
    if (!elClasses.has(cls.slice(1))) return false;
  }
  rest = rest.replace(/\.[A-Za-z0-9_-]+/g, "");

  // ID
  const idMatch = rest.match(/#[A-Za-z0-9_-]+/);
  if (idMatch && el.id !== idMatch[0].slice(1)) return false;
  rest = rest.replace(/#[A-Za-z0-9_-]+/g, "");

  // Tag
  const tag = rest.trim();
  if (tag && tag !== "*" && el.tagName !== tag.toUpperCase()) return false;
  return true;
}

function matchesComplex(el, complex) {
  const tokens = complex.trim().split(/\s+/).filter(Boolean);
  if (tokens.length === 0) return false;
  if (!matchesSimple(el, tokens[tokens.length - 1])) return false;
  let cur = el.parentNode;
  for (let i = tokens.length - 2; i >= 0; i -= 1) {
    let matched = false;
    while (cur && cur.nodeType === 1) {
      if (matchesSimple(cur, tokens[i])) {
        matched = true;
        cur = cur.parentNode;
        break;
      }
      cur = cur.parentNode;
    }
    if (!matched) return false;
  }
  return true;
}

function parseAttributes(attrStr) {
  const attrs = {};
  const re = /([a-zA-Z0-9_:-]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?/g;
  let m;
  while ((m = re.exec(attrStr || "")) !== null) {
    const key = m[1].toLowerCase();
    attrs[key] = m[2] ?? m[3] ?? m[4] ?? "";
  }
  return attrs;
}

export function createDomFromHtml(html, { url = "https://example.com/", selection = "" } = {}) {
  const root = new ElementNode("document", {}, null);
  const stack = [root];
  const tokenRe = /<!--[\s\S]*?-->|<\/([a-zA-Z0-9-]+)\s*>|<([a-zA-Z0-9-]+)([^>]*?)(\/?)>|([^<]+)/g;

  let m;
  while ((m = tokenRe.exec(html)) !== null) {
    const [full, closeTag, openTag, attrStr, selfClose, text] = m;
    if (full.startsWith("<!--")) continue;
    if (closeTag) {
      const upper = closeTag.toUpperCase();
      for (let i = stack.length - 1; i > 0; i -= 1) {
        if (stack[i].tagName === upper) {
          stack.length = i;
          break;
        }
      }
    } else if (openTag) {
      const parent = stack[stack.length - 1];
      const el = new ElementNode(openTag, parseAttributes(attrStr), parent);
      parent.childNodes.push(el);
      if (!selfClose && !VOID_TAGS.has(openTag.toLowerCase())) {
        stack.push(el);
      }
    } else if (text) {
      const parent = stack[stack.length - 1];
      parent.childNodes.push(new TextNode(text, parent));
    }
  }

  const titleEl = root.querySelector("title");
  const doc = {
    URL: url,
    title: titleEl ? titleEl.textContent.trim() : "",
    body: root.querySelector("body") || root,
    documentElement: root.querySelector("html") || root,
    querySelector: (s) => root.querySelector(s),
    querySelectorAll: (s) => root.querySelectorAll(s),
  };

  const parsedUrl = new URL(url);
  const win = {
    location: {
      href: parsedUrl.href,
      hostname: parsedUrl.hostname,
      protocol: parsedUrl.protocol,
    },
    getSelection: () => ({ toString: () => selection }),
    getComputedStyle: (el) => ({
      display: el.style?.display || "block",
      visibility: el.style?.visibility || "visible",
      opacity: el.style?.opacity || "1",
    }),
  };

  return { doc, win };
}
