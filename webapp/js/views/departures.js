import { getDepartures } from '../api.js';

export default {
    title: 'Avgångar',

    render: async (container, params = {}) => {
        const stopId = params.gid;

        if (!stopId) {
            container.innerHTML = '<p class="text-center error">Giltigt GID saknas.</p>';
            return;
        }

        container.innerHTML = '<div class="center-content"><div class="spinner"></div>Loading...</div>';

        const data = await getDepartures(stopId);

        if (data.error) {
            container.innerHTML = `<p class="text-center error">${data.error}</p>`;
            return;
        }

        const stopName = data.stop?.name || 'Hållplats';

        container.innerHTML = `
            <div class="card dep-header">
                <h2>${stopName}</h2>
                <span class="dep-clock" id="dep-clock"></span>
            </div>

            <div class="card departures-list">
                ${renderDepartures(data.departures)}
            </div>
        `;

        // Start live clock
        const clockEl = document.getElementById('dep-clock');
        const tick = () => {
            const now = new Date();
            clockEl.textContent = now.toLocaleTimeString('sv-SE', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
        };
        tick();
        const timer = setInterval(tick, 1000);

        // Clean up when navigating away
        const observer = new MutationObserver(() => {
            if (!document.contains(clockEl)) {
                clearInterval(timer);
                observer.disconnect();
            }
        });
        observer.observe(container.parentNode || document.body, { childList: true, subtree: true });
    }
};

const modeEmoji = { bus: '🚌', tram: '🚊', train: '🚆', ferry: '⛴' };

function renderDepartures(departures) {
    if (!departures || departures.length === 0) {
        return '<p class="text-secondary text-center">Inga avgångar närmaste timmen.</p>';
    }

    return departures.map(dep => {
        const emoji = modeEmoji[dep.transportMode] || '🚌';
        const bgColor = dep.backgroundColor || '#666';
        const fgColor = dep.foregroundColor || '#fff';
        const isRealtime = dep.realtime;
        const isCancelled = dep.isCancelled;

        // Time display: cancelled, delayed (planned strikethrough + estimated), or normal
        let timeHtml = '';
        if (isCancelled) {
            timeHtml = '<span class="time-cancelled">Inställd</span>';
        } else if (dep.estimatedTimeStr) {
            timeHtml = `<span class="time-sched">${dep.plannedTimeStr}</span> <span class="time-est">${dep.estimatedTimeStr}</span>`;
        } else if (dep.time) {
            timeHtml = `<span class="time-real">${dep.time}</span>`;
            if (isRealtime) timeHtml += ' <span class="rt-dot">●</span>';
        }

        const platformText = dep.platform ? `Läge ${dep.platform}` : '';
        const cancelledClass = isCancelled ? ' cancelled' : '';

        return `
        <div class="departure-row${cancelledClass}">
            <span class="mode-emoji">${emoji}</span>
            <span class="line-box" style="background-color: ${bgColor}; color: ${fgColor}">
                ${dep.line}
            </span>
            <div class="departure-info">
                <span class="departure-dest">${dep.destination}</span>
                <div class="departure-meta">${platformText}</div>
            </div>
            <div class="time-col">${timeHtml}</div>
        </div>
        `;
    }).join('');
}
