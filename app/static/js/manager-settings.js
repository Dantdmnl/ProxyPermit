// ===== EXPORT MODAL LOGIC =====
let _exportModalEscHandler = null;

// Open the export modal
function openExportModal() {
    if (appConfig.canManageProxy === false) { requireRulesWritable(); return; }
    const modal = document.getElementById('exportModal');
    if (modal) modal.classList.add('show');
    document.body.classList.add('modal-open');
    const fmt = document.getElementById('exportFormat');
    if (fmt) fmt.value = 'domain';
    if (_exportModalEscHandler) document.removeEventListener('keydown', _exportModalEscHandler);
    _exportModalEscHandler = function(e) { if (e.key === 'Escape') closeExportModal(); };
    document.addEventListener('keydown', _exportModalEscHandler);
}

// Close the export modal
function closeExportModal() {
    const modal = document.getElementById('exportModal');
    if (modal) modal.classList.remove('show');
    document.body.classList.remove('modal-open');
    if (_exportModalEscHandler) {
        document.removeEventListener('keydown', _exportModalEscHandler);
        _exportModalEscHandler = null;
    }
}

// Export with chosen format (regex or domain/wildcard)
async function exportWhitelistWithFormat() {
    if (appConfig.canManageProxy === false) { requireRulesWritable(); return; }
    const btn = document.getElementById('exportDownloadBtn');
    try {
        if (btn) { btn.disabled = true; btn.textContent = I18n.t('Exporting…'); }
        const fmt = document.getElementById('exportFormat')?.value || 'domain';
        showToast('info', I18n.t('Exporting…'), I18n.t('Whitelist wordt geëxporteerd'));

        if (!navigator.onLine) {
            showToast('error', I18n.t('Geen verbinding'), I18n.t('Je bent offline. Exporteren vereist een actieve verbinding.'));
            return;
        }

        const response = await fetchWithTimeout('/api/export?format=' + encodeURIComponent(fmt), {}, 15);
        if (!response.ok) {
            const errorText = await response.text();
            throw new Error(`HTTP ${response.status}: ${errorText || 'Export gefaald'}`);
        }

        const text = await response.text();
        const blob = new Blob([text], { type: 'text/plain;charset=utf-8' });
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `whitelist_export_${fmt}_${formatTimestampForFilename(new Date().toISOString())}.txt`;
        document.body.appendChild(a);
        a.click();
        window.URL.revokeObjectURL(url);
        document.body.removeChild(a);
        closeExportModal();
        showToast('success', I18n.t('Exported'), I18n.t('Whitelist succesvol gedownload'));
    } catch (error) {
        handleApiError(error, 'export');
    } finally {
        if (btn) { btn.disabled = false; btn.textContent = I18n.t('Downloaden'); }
    }
}
