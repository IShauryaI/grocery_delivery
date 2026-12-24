// Shared by the shopper and store pages.

function escapeHtml(value) {
    const box = document.createElement('div');
    box.textContent = value;
    return box.innerHTML.replaceAll('"', '&quot;').replaceAll("'", '&#39;');
}

function csrfToken() {
    return document.querySelector('meta[name="csrf-token"]').content;
}

function send(url, data) {
    return fetch(url, {method: 'POST', body: data, headers: {'X-CSRFToken': csrfToken()}});
}

// Give every text value from the server back in a form that is safe to put on the page.
function safeRow(row) {
    return Object.fromEntries(Object.entries(row).map(([key, value]) => [key, escapeHtml(value ?? '')]));
}
