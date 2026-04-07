import { getJourneys, searchStops } from '../api.js';

let fromGid = '';
let toGid = '';
let selectedDate = '';
let timeMode = 'now'; // 'now', 'departure', 'arrival'
let documentClickHandler = null;

const MONTH_NAMES = ['Januari', 'Februari', 'Mars', 'April', 'Maj', 'Juni',
    'Juli', 'Augusti', 'September', 'Oktober', 'November', 'December'];
const MONTH_SHORT = ['jan', 'feb', 'mar', 'apr', 'maj', 'jun',
    'jul', 'aug', 'sep', 'okt', 'nov', 'dec'];
const DAY_HEADERS = ['Mån', 'Tis', 'Ons', 'Tor', 'Fre', 'Lör', 'Sön'];

function toDateStr(d) {
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

function formatDateShort(dateStr) {
    const [, m, d] = dateStr.split('-');
    return `${parseInt(d)} ${MONTH_SHORT[parseInt(m) - 1]}`;
}

export default {
    title: 'Reseplanerare',

    render: async (container) => {
        container.innerHTML = `
            <div class="card space-y-4">
                <div class="autocomplete-wrapper">
                    <div class="input-group">
                        <span class="input-icon">📍</span>
                        <input type="text" class="input-field" placeholder="Från..." id="from-input" autocomplete="off">
                        <span class="input-clear hidden" id="from-clear">✕</span>
                    </div>
                    <div class="autocomplete-dropdown hidden" id="from-dropdown"></div>
                </div>

                <div class="text-center">
                    <button id="swap-btn" class="btn btn-secondary" style="width: auto; padding: 4px 16px; font-size: 1.2rem;">↕</button>
                </div>

                <div class="autocomplete-wrapper">
                    <div class="input-group">
                        <span class="input-icon">🏁</span>
                        <input type="text" class="input-field" placeholder="Till..." id="to-input" autocomplete="off">
                        <span class="input-clear hidden" id="to-clear">✕</span>
                    </div>
                    <div class="autocomplete-dropdown hidden" id="to-dropdown"></div>
                </div>

                <div class="time-mode-row">
                    <span class="time-badge active" id="mode-now">🕐 Resa nu</span>
                    <span class="time-badge" id="mode-departure">Välj avgångstid</span>
                    <span class="time-badge" id="mode-arrival">Välj ankomsttid</span>
                </div>

                <div id="time-detail" class="time-detail hidden">
                    <div class="time-detail-header">
                        <span id="time-detail-label" class="text-secondary">Välj datum och tid</span>
                    </div>
                    <div class="time-detail-inputs">
                        <span class="time-badge" id="date-pick-btn">📅 Idag</span>
                        <input type="text" class="time-text-input" id="time-input" placeholder="HH:MM" maxlength="5" inputmode="numeric">
                    </div>
                    <div id="calendar-popup" class="calendar-popup hidden"></div>
                </div>

                <button class="btn btn-primary" id="search-btn">Sök resa</button>
                <div id="search-error" class="error-msg hidden"></div>
            </div>

            <div id="results" class="journey-results hidden"></div>
        `;
    },

    setup: () => {
        fromGid = '';
        toGid = '';
        selectedDate = '';
        timeMode = 'now';

        const fromInput = document.getElementById('from-input');
        const toInput = document.getElementById('to-input');
        const fromDropdown = document.getElementById('from-dropdown');
        const toDropdown = document.getElementById('to-dropdown');
        const fromClear = document.getElementById('from-clear');
        const toClear = document.getElementById('to-clear');
        const swapBtn = document.getElementById('swap-btn');
        const searchBtn = document.getElementById('search-btn');
        const resultsContainer = document.getElementById('results');
        const errorDiv = document.getElementById('search-error');

        const modeNow = document.getElementById('mode-now');
        const modeDep = document.getElementById('mode-departure');
        const modeArr = document.getElementById('mode-arrival');
        const timeDetail = document.getElementById('time-detail');
        const timeDetailLabel = document.getElementById('time-detail-label');
        const datePickBtn = document.getElementById('date-pick-btn');
        const timeInput = document.getElementById('time-input');
        const calendarPopup = document.getElementById('calendar-popup');

        let calendarYear = new Date().getFullYear();
        let calendarMonth = new Date().getMonth();

        // Autocomplete setup for both fields
        setupAutocomplete(fromInput, fromDropdown, fromClear, (gid) => { fromGid = gid; });
        setupAutocomplete(toInput, toDropdown, toClear, (gid) => { toGid = gid; });

        function setActiveMode(mode) {
            timeMode = mode;
            modeNow.classList.toggle('active', mode === 'now');
            modeDep.classList.toggle('active', mode === 'departure');
            modeArr.classList.toggle('active', mode === 'arrival');

            if (mode === 'now') {
                timeDetail.classList.add('hidden');
                selectedDate = '';
                timeInput.value = '';
                closeCalendar();
            } else {
                timeDetail.classList.remove('hidden');
                timeDetailLabel.textContent = mode === 'departure' ? 'Avgångstid' : 'Ankomsttid';
                // Default to today if no date selected
                if (!selectedDate) {
                    setDate(toDateStr(new Date()));
                }
                if (!timeInput.value) {
                    const now = new Date();
                    timeInput.value = String(now.getHours()).padStart(2, '0') + ':' + String(now.getMinutes()).padStart(2, '0');
                }
            }
        }

        function setDate(dateStr) {
            selectedDate = dateStr;
            if (dateStr) {
                const today = toDateStr(new Date());
                if (dateStr === today) {
                    datePickBtn.textContent = '📅 Idag';
                } else {
                    datePickBtn.textContent = `📅 ${formatDateShort(dateStr)}`;
                }
                datePickBtn.classList.add('active');
            } else {
                datePickBtn.textContent = '📅 Idag';
                datePickBtn.classList.remove('active');
            }
        }

        function openCalendar() {
            if (selectedDate) {
                const [y, m] = selectedDate.split('-');
                calendarYear = parseInt(y);
                calendarMonth = parseInt(m) - 1;
            } else {
                calendarYear = new Date().getFullYear();
                calendarMonth = new Date().getMonth();
            }
            renderCalendar();
            calendarPopup.classList.remove('hidden');
        }

        function closeCalendar() {
            calendarPopup.classList.add('hidden');
        }

        function renderCalendar() {
            const today = toDateStr(new Date());
            const maxDate = new Date();
            maxDate.setDate(maxDate.getDate() + 90);
            const maxDateStr = toDateStr(maxDate);

            const firstDay = new Date(calendarYear, calendarMonth, 1);
            const lastDay = new Date(calendarYear, calendarMonth + 1, 0);
            let startOffset = firstDay.getDay() - 1;
            if (startOffset < 0) startOffset = 6;

            let html = `
                <div class="calendar-header">
                    <button id="cal-prev">◀</button>
                    <span>${MONTH_NAMES[calendarMonth]} ${calendarYear}</span>
                    <button id="cal-next">▶</button>
                </div>
                <div class="calendar-grid">
                    ${DAY_HEADERS.map(d => `<div class="day-header">${d}</div>`).join('')}
            `;

            for (let i = 0; i < startOffset; i++) {
                html += '<div class="day empty"></div>';
            }

            for (let d = 1; d <= lastDay.getDate(); d++) {
                const dateStr = `${calendarYear}-${String(calendarMonth + 1).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
                const isToday = dateStr === today;
                const isSelected = dateStr === selectedDate;
                const isPast = dateStr < today;
                const isFuture = dateStr > maxDateStr;
                const disabled = isPast || isFuture;

                const classes = ['day'];
                if (isToday) classes.push('today');
                if (isSelected) classes.push('selected');
                if (disabled) classes.push('disabled');

                html += `<div class="${classes.join(' ')}" ${disabled ? '' : `data-date="${dateStr}"`}>${d}</div>`;
            }

            html += '</div>';
            calendarPopup.innerHTML = html;

            document.getElementById('cal-prev').addEventListener('click', (e) => {
                e.stopPropagation();
                calendarMonth--;
                if (calendarMonth < 0) { calendarMonth = 11; calendarYear--; }
                renderCalendar();
            });
            document.getElementById('cal-next').addEventListener('click', (e) => {
                e.stopPropagation();
                calendarMonth++;
                if (calendarMonth > 11) { calendarMonth = 0; calendarYear++; }
                renderCalendar();
            });

            calendarPopup.querySelectorAll('.day[data-date]').forEach(cell => {
                cell.addEventListener('click', (e) => {
                    e.stopPropagation();
                    setDate(cell.dataset.date);
                    closeCalendar();
                });
            });
        }

        // Auto-format time input
        timeInput.addEventListener('input', () => {
            let v = timeInput.value.replace(/[^0-9]/g, '');
            if (v.length > 4) v = v.slice(0, 4);
            if (v.length >= 3) v = v.slice(0, 2) + ':' + v.slice(2);
            timeInput.value = v;
        });

        function getTimeValue() {
            const v = timeInput.value.trim();
            if (/^\d{2}:\d{2}$/.test(v)) return v;
            return '';
        }

        // Mode buttons
        modeNow.addEventListener('click', () => setActiveMode('now'));
        modeDep.addEventListener('click', () => setActiveMode('departure'));
        modeArr.addEventListener('click', () => setActiveMode('arrival'));

        // Calendar button
        datePickBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            if (calendarPopup.classList.contains('hidden')) {
                openCalendar();
            } else {
                closeCalendar();
            }
        });

        // Swap
        swapBtn.addEventListener('click', () => {
            const tmpName = fromInput.value;
            const tmpGid = fromGid;
            fromInput.value = toInput.value;
            fromGid = toGid;
            toInput.value = tmpName;
            toGid = tmpGid;

            fromClear.classList.toggle('hidden', !fromInput.value);
            toClear.classList.toggle('hidden', !toInput.value);
        });

        // Search
        searchBtn.addEventListener('click', async () => {
            if (!fromGid || !toGid) {
                errorDiv.textContent = 'Välj både start- och målhållplats';
                errorDiv.classList.remove('hidden');
                return;
            }

            errorDiv.classList.add('hidden');
            resultsContainer.innerHTML = '<div class="center-content"><div class="spinner"></div></div>';
            resultsContainer.classList.remove('hidden');

            let timeVal, dateVal, relateTo;
            if (timeMode === 'now') {
                timeVal = undefined;
                dateVal = undefined;
                relateTo = undefined;
            } else {
                timeVal = getTimeValue() || undefined;
                dateVal = selectedDate || undefined;
                relateTo = timeMode; // 'departure' or 'arrival'
            }

            const journeys = await getJourneys(fromGid, toGid, timeVal, dateVal, relateTo);

            if (!journeys || journeys.length === 0) {
                resultsContainer.innerHTML = '<div class="card"><p class="text-center text-secondary">Inga resor hittades.</p></div>';
                return;
            }

            resultsContainer.innerHTML = journeys.map(renderJourney).join('');
        });

        // Close dropdowns and calendar when clicking outside
        documentClickHandler = (e) => {
            if (!e.target.closest('.autocomplete-wrapper')) {
                fromDropdown.classList.add('hidden');
                toDropdown.classList.add('hidden');
            }
            if (!e.target.closest('.calendar-popup') && !e.target.closest('#date-pick-btn')) {
                closeCalendar();
            }
        };
        document.addEventListener('click', documentClickHandler);
    },

    cleanup: () => {
        if (documentClickHandler) {
            document.removeEventListener('click', documentClickHandler);
            documentClickHandler = null;
        }
        fromGid = '';
        toGid = '';
        selectedDate = '';
        timeMode = 'now';
    }
};

function setupAutocomplete(input, dropdown, clearBtn, onSelect) {
    let timeout;

    input.addEventListener('input', () => {
        clearTimeout(timeout);
        const query = input.value.trim();

        clearBtn.classList.toggle('hidden', !query);

        if (query.length < 2) {
            dropdown.classList.add('hidden');
            return;
        }

        onSelect('');

        timeout = setTimeout(async () => {
            dropdown.innerHTML = '<div class="autocomplete-item loading">Söker...</div>';
            dropdown.classList.remove('hidden');

            const results = await searchStops(query);

            if (!results || results.length === 0) {
                dropdown.innerHTML = '<div class="autocomplete-item loading">Inga träffar</div>';
                return;
            }

            dropdown.innerHTML = results.map(stop => `
                <div class="autocomplete-item" data-gid="${stop.gid}" data-name="${stop.name}">
                    <span class="autocomplete-name">🚏 ${stop.name}</span>
                    <span class="autocomplete-municipality">${stop.municipality || ''}</span>
                </div>
            `).join('');

            dropdown.querySelectorAll('.autocomplete-item[data-gid]').forEach(item => {
                item.addEventListener('click', () => {
                    input.value = item.dataset.name;
                    onSelect(item.dataset.gid);
                    dropdown.classList.add('hidden');
                    clearBtn.classList.remove('hidden');
                });
            });
        }, 300);
    });

    input.addEventListener('focus', () => {
        if (dropdown.children.length > 0 && !input.value.trim()) {
            // Don't show empty dropdown
        } else if (dropdown.innerHTML && input.value.trim().length >= 2) {
            dropdown.classList.remove('hidden');
        }
    });

    clearBtn.addEventListener('click', () => {
        input.value = '';
        onSelect('');
        dropdown.classList.add('hidden');
        clearBtn.classList.add('hidden');
        input.focus();
    });
}

function renderJourney(j) {
    const depTime = j.departure || '?';
    const arrTime = j.arrival || '?';
    const duration = j.duration || `${j.durationMinutes} min`;
    const changes = j.changes ?? 0;

    return `
    <div class="journey-card card" style="border-left: 4px solid var(--accent)">
        <div class="journey-header">
            <span class="journey-times">${depTime} → ${arrTime}</span>
            <span class="text-secondary">⏱ ${duration} · ${changes} byte${changes !== 1 ? 'n' : ''}</span>
        </div>
        <div class="legs-list">
            ${(j.legs || []).map(renderLeg).join('')}
        </div>
    </div>
    `;
}

function renderLeg(leg) {
    if (leg.type === 'walk') {
        return `
        <div class="leg-row leg-walk">
            <span class="leg-icon">🚶</span>
            <span class="leg-detail">Gå till ${leg.to}</span>
            <span class="leg-time text-secondary">${leg.departure} – ${leg.arrival}</span>
        </div>`;
    }

    const bgColor = leg.colors?.bg || '#666';
    const fgColor = leg.colors?.fg || '#fff';

    return `
    <div class="leg-row">
        <span class="line-box" style="background-color: ${bgColor}; color: ${fgColor}; width: 36px; height: 22px; font-size: 0.8rem;">${leg.line}</span>
        <div class="leg-detail">
            <div>${leg.direction || ''}</div>
            <div class="text-secondary" style="font-size: 0.75rem;">${leg.departure} ${leg.from} → ${leg.arrival} ${leg.to}</div>
        </div>
    </div>`;
}
