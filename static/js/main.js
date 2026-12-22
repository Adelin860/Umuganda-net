(() => {
  const menu = document.querySelector('.menu');
  const links = document.querySelector('.public-nav-links');
  if (menu && links) {
    const setMenu = open => {
      links.classList.toggle('open', open);
      menu.setAttribute('aria-expanded', open);
    };
    menu.addEventListener('click', () => setMenu(!links.classList.contains('open')));
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape' && links.classList.contains('open')) {
        setMenu(false);
        menu.focus();
      }
    });
  }

  const dialogOpeners = new WeakMap();
  document.querySelectorAll('[data-open-dialog]').forEach(button => {
    button.addEventListener('click', () => {
      const dialog = document.getElementById(button.dataset.openDialog);
      if (dialog) {
        dialogOpeners.set(dialog, button);
        dialog.showModal();
      }
    });
  });

  document.querySelectorAll('[data-close-dialog]').forEach(button => {
    button.addEventListener('click', () => {
      const dialog = button.closest('dialog');
      if (dialog) dialog.close();
    });

    document.querySelectorAll('dialog').forEach(dialog => {
      dialog.addEventListener('close', () => {
        const opener = dialogOpeners.get(dialog);
        if (opener) opener.focus();
      });
    });
  });

  // Highlight the current section in the navigation
  const here = location.pathname;
  document.querySelectorAll(
    '.public-nav-links a:not(.btn), .staff-nav a, .staff-bottom-nav a'
  ).forEach(a => {
    const path = a.pathname;
    if (here === path || (path !== '/' && here.startsWith(path))) a.setAttribute('aria-current', 'page');
  });

  // Label table cells so rows can stack on phones
  document.querySelectorAll('table').forEach(table => {
    const heads = [...table.querySelectorAll('th')].map(th => th.textContent.trim());
    table.querySelector('th')?.parentElement.classList.add('head');
    table.querySelectorAll('tr').forEach(row => {
      [...row.querySelectorAll('td')].forEach((td, i) => {
        if (!td.colSpan || td.colSpan === 1) if (heads[i]) td.dataset.label = heads[i];
      });

    });
  });

  document.querySelectorAll('[data-report-url]').forEach(row => {
    const openReport = () => {
      window.location.href = row.dataset.reportUrl;
    };
    row.addEventListener('click', event => {
      if (!event.target.closest('a')) openReport();
    });
    row.addEventListener('keydown', event => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        openReport();
      }
    });
  });

  // Prevent double submits and show progress
  document.querySelectorAll('form[method="post"]').forEach(form => {
    form.addEventListener('submit', () => {
      const button = form.querySelector('[type="submit"]');
      setTimeout(() => { button.disabled = true; button.setAttribute('aria-busy', 'true'); });
    });
  });
  window.addEventListener('pageshow', () =>
    document.querySelectorAll('[aria-busy]').forEach(b => { b.disabled = false; b.removeAttribute('aria-busy'); }));

  const locationButton = document.querySelector('#use-location');
  if (locationButton) {
    locationButton.addEventListener('click', () => {
      const status = document.querySelector('#location-status');
      if (!navigator.geolocation) {
        status.textContent = 'Location is not available in this browser.';
        return;
      }
      status.textContent = 'Getting your location...';
      navigator.geolocation.getCurrentPosition(position => {
        document.querySelector('[name="latitude"]').value = position.coords.latitude.toFixed(6);
        document.querySelector('[name="longitude"]').value = position.coords.longitude.toFixed(6);
        status.textContent = 'Location captured.';
      }, () => {
        status.textContent = 'Location was not captured. You can still submit the report.';
      });
    });
  }

  const copyButton = document.querySelector('#copy-code');
  if (copyButton) {
    copyButton.addEventListener('click', async () => {
      await navigator.clipboard.writeText(copyButton.dataset.code);
      copyButton.textContent = 'Copied';
    });
  }
})();
