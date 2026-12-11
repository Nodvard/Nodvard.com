(() => {
  'use strict';

  const ui = document.getElementById('submission-ui');
  if (!ui) return;
  const en = document.documentElement.lang === 'en';
  const t = (de, english) => en ? english : de;
  const tabs = [...ui.querySelectorAll('[role="tab"]')];
  const guides = document.querySelectorAll('[data-submission-guide]');
  const discord = document.getElementById('discord-result');
  const github = document.getElementById('github-result');
  const status = document.getElementById('submission-status');
  const issueBase = 'https://github.com/Nodvard/Nodvard.com/issues/new';
  const issueLimit = 7500;
  const imageReference = /^(?:[a-z0-9.-]+(?::[0-9]+)?\/)?(?:[a-z0-9]+(?:[._-]+[a-z0-9]+)*\/)*[a-z0-9]+(?:[._-]+[a-z0-9]+)*:([A-Za-z0-9_][A-Za-z0-9_.-]{0,127})(?:@sha256:[a-f0-9]{64})?$/;

  function hideResults() {
    discord.hidden = true;
    github.hidden = true;
    status.textContent = '';
  }

  function activate(tab) {
    for (const item of tabs) {
      const chosen = item === tab;
      item.tabIndex = chosen ? 0 : -1;
      item.setAttribute('aria-selected', String(chosen));
      document.getElementById(item.getAttribute('aria-controls')).hidden = !chosen;
    }
    for (const guide of guides) guide.hidden = guide.dataset.submissionGuide !== tab.id;
    hideResults();
    tab.focus();
  }

  tabs.forEach((tab, index) => {
    tab.addEventListener('click', () => activate(tab));
    tab.addEventListener('keydown', event => {
      const target = {
        ArrowLeft: tabs[(index + tabs.length - 1) % tabs.length],
        ArrowRight: tabs[(index + 1) % tabs.length],
        Home: tabs[0],
        End: tabs[tabs.length - 1],
      }[event.key];
      if (target) {
        event.preventDefault();
        activate(target);
      }
    });
  });

  function isWebLink(value) {
    if (!/^https?:\/\/[^/\s]/i.test(value) || /[\s\\]/u.test(value)) return false;
    try {
      const url = new URL(value);
      return url.hostname && !url.username && !url.password;
    } catch {
      return false;
    }
  }

  function validPorts(value) {
    return value === '-' || value.split(',').every(port => {
      const match = /^\s*(?:([1-9][0-9]{0,4}):)?([1-9][0-9]{0,4})\/(?:tcp|udp)\s*$/i.exec(port);
      return match && Number(match[1] || 1) <= 65535 && Number(match[2]) <= 65535;
    });
  }

  function fieldError(field, value) {
    if (!value.trim()) return t('Fülle dieses Feld aus.', 'Fill in this field.');
    if (field.maxLength > 0 && value.length > field.maxLength) {
      return t('Kürze diesen Eintrag.', 'Shorten this entry.');
    }
    if ((field.name === 'quelle' || field.name === 'link') && !isWebLink(value)) {
      return t('Gib einen vollständigen Link mit https:// oder http:// ein.', 'Enter a full link starting with https:// or http://.');
    }
    if (field.name === 'image') {
      const tag = imageReference.exec(value)?.[1];
      if (!tag || !/[0-9]/.test(tag) || /latest/i.test(tag)) {
        return t('Gib ein Image mit fester Version ein, zum Beispiel redis:7.4.1.', 'Enter an image with a fixed version, such as redis:7.4.1.');
      }
    }
    if (field.name === 'ports' && !validPorts(value)) {
      return t('Gib Ports von 1 bis 65535 mit /tcp oder /udp ein, oder - für keine.', 'Enter ports from 1 to 65535 with /tcp or /udp, or - for none.');
    }
    if (field.name === 'proxmox' && !/^\d{1,3}(?:\.\d{1,3}){1,2}(?:-\d{1,3})?$/.test(value)) {
      return t('Gib eine Proxmox-VE-Version ein, zum Beispiel 9.1.1.', 'Enter a Proxmox VE version, such as 9.1.1.');
    }
    return '';
  }

  function showResult(section) {
    section.hidden = false;
    section.querySelector('h2').focus();
  }

  function showDiscord(art, fields) {
    const block = JSON.stringify({ format: 'nodvard-scripts/1', art, ...fields }, null, 2);
    const fits = block.length <= 4000;
    discord.querySelector('[data-discord-limit]').hidden = fits;
    discord.querySelector('[data-discord-instructions]').hidden = !fits;
    discord.querySelector('[data-discord-choice]').textContent = art === 'wunsch' ? 'Wunsch' : 'Einreichung';
    const field = document.getElementById('discord-block');
    field.value = fits ? block : '';
    showResult(discord);
    if (fits) copyField(field);
  }

  function issueLink(art, fields, form) {
    const wunsch = art === 'wunsch';
    const title = (wunsch ? t('Skriptwunsch', 'Script request') : t('Skripteinreichung', 'Script submission')) + ': ' + fields.app;
    const url = new URL(issueBase);
    url.searchParams.set('template', wunsch ? 'skript-wunsch.yml' : 'skript-einreichen.yml');
    url.searchParams.set('title', title);
    const manualUrl = url.href;
    const category = form.elements.kategorie.selectedOptions[0].textContent;
    url.searchParams.set('body', wunsch ? fields.zweck : title + '\n' + fields.image);

    for (const [key, value] of Object.entries(fields)) {
      if (typeof value === 'boolean') continue;
      url.searchParams.set(key, key === 'kategorie' ? category : value);
    }
    if (url.href.length <= issueLimit) return { href: url.href };
    if (wunsch) {
      // The full purpose remains in the corresponding issue form field.
      url.searchParams.set('body', title);
      if (url.href.length <= issueLimit) return { href: url.href };
    } else {
      const points = Array.from(fields.compose);
      const suffix = '\n\n# ' + t('Gekürzt. Bitte vollständigen Compose-Inhalt einfügen.', 'Truncated. Paste the full Compose contents.');
      url.searchParams.set('compose', suffix);
      if (url.href.length <= issueLimit) {
        // Find the longest prefix that fits after URL encoding, without splitting Unicode characters.
        let low = 0;
        let high = points.length;
        while (low < high) {
          const mid = Math.ceil((low + high) / 2);
          url.searchParams.set('compose', points.slice(0, mid).join('') + suffix);
          if (url.href.length <= issueLimit) low = mid;
          else high = mid - 1;
        }
        url.searchParams.set('compose', points.slice(0, low).join('') + suffix);
        return { href: url.href, truncated: true, copy: fields.compose };
      }
    }
    const copy = Object.entries(fields).filter(([, value]) => typeof value !== 'boolean').map(([key, value]) => {
      const label = form.elements[key].labels[0].textContent;
      return label + '\n' + (key === 'kategorie' ? category : value);
    }).join('\n\n');
    return { href: manualUrl, manual: true, copy };
  }

  function showGitHub(art, fields, form) {
    const result = issueLink(art, fields, form);
    const link = document.getElementById('github-link');
    link.href = result.href;
    github.querySelector('[data-github-truncated]').hidden = !result.truncated;
    github.querySelector('[data-github-manual]').hidden = !result.manual;
    github.querySelector('[data-github-checkboxes]').hidden = art === 'wunsch';
    github.querySelector('[data-github-copy]').hidden = !result.copy;
    github.querySelector('[data-compose-label]').hidden = !result.truncated;
    github.querySelector('[data-fields-label]').hidden = !result.manual;
    document.getElementById('github-copy').value = result.copy || '';
    showResult(github);
    if (!result.copy) link.click();
  }

  function suggestApps(form) {
    const input = form.elements.app;
    const box = form.querySelector('[data-submission-matches]');
    const status = box.querySelector('[role="status"]');
    const list = box.querySelector('ul');
    const compare = compareEntries(document.documentElement.lang);
    function update() {
      const term = normalizeSearch(input.value);
      const matches = searchMatcher(term);
      const rank = entryRanker(term);
      const suggestions = term.length < 2 ? [] : nodvardScripts.entries
        .filter(entry => matches(entry.nameSearch) || entry.aliasSearch.some(matches))
        .sort((a, b) => rank(b) - rank(a) || compare(a, b)).slice(0, 5);
      const items = suggestions.map(entry => {
        const item = document.createElement('li');
        const link = document.createElement('a');
        link.href = entry.id + '.html';
        link.textContent = entry.name;
        item.append(link);
        return item;
      });
      box.hidden = !items.length;
      list.replaceChildren(...items);
      if (items.length === 1) status.textContent = status.dataset.one;
      else status.textContent = items.length ? status.dataset.many.replace('{n}', items.length) : '';
    }
    input.addEventListener('input', update);
    update();
  }

  for (const form of ui.querySelectorAll('form')) {
    if (typeof nodvardScripts !== 'undefined' && typeof entryRanker === 'function') suggestApps(form);
    form.addEventListener('input', event => {
      event.target.setCustomValidity('');
      hideResults();
    });
    form.addEventListener('submit', event => {
      event.preventDefault();
      hideResults();
      const fields = {};
      for (const field of form.elements) {
        if (!field.name) continue;
        if (field.type === 'checkbox') {
          fields[field.name] = field.checked;
        } else {
          const value = field.name === 'compose' ? field.value : field.value.trim();
          field.setCustomValidity(fieldError(field, value));
          fields[field.name] = value;
        }
      }
      if (!form.reportValidity()) return;
      const art = form.dataset.kind;
      if (event.submitter?.value === 'github') showGitHub(art, fields, form);
      else showDiscord(art, fields);
    });
  }

  async function copyField(field) {
    try {
      await navigator.clipboard.writeText(field.value);
      status.textContent = t('Kopiert.', 'Copied.');
    } catch {
      if (field.closest('.submission-result').hidden) return;
      field.focus();
      field.select();
      status.textContent = t('Text markiert. Kopiere ihn über das Kontextmenü oder die Tastatur.',
        'Text selected. Copy it using the context menu or keyboard.');
    }
  }

  for (const button of ui.querySelectorAll('[data-copy-field]')) {
    button.addEventListener('click', () => copyField(document.getElementById(button.dataset.copyField)));
  }

  ui.hidden = false;
})();
