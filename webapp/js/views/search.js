import { searchStops } from '../api.js';

const WALLETS = [
    { coin: 'BTC', icon: '/icons/crypto/bitcoin.svg', id: 'btc-addr', addr: 'bc1qqtsutnq3fcmxqjl5487yl4xrxxlqn5mwfk3xqq' },
    { coin: 'ETH', icon: '/icons/crypto/ethereum.svg', id: 'eth-addr', addr: '0xE9F90c7af7b39D416A34039302258A45CAC05Cdb' },
    { coin: 'SOL', icon: '/icons/crypto/solana.svg', id: 'sol-addr', addr: 'TmzoiT1FnewedWEPza8BzQVuGuNhdFi45NBDpJU9qbT' },
    { coin: 'ADA', icon: '/icons/crypto/cardano.svg', id: 'ada-addr', addr: 'addr1qyyjvem0453rq9jz8s536nd3k63x2gmlk2we6eh24rn2nfy6hyw6g9meark9yuc7ad8c029jdjdc54rntd46mug6qn0qsk28y9' },
    { coin: 'TRX', icon: '/icons/crypto/tron.svg', id: 'trx-addr', addr: 'TFeT7yXCXXVvP1k8xrGmkczgDiG3z3XroT' },
    { coin: 'DOGE', icon: '/icons/crypto/dogecoin.svg', id: 'doge-addr', addr: 'D67WrLjuz5xwU8Qr8FjAEZKhyZCgoknBCA' },
    { coin: 'TON', icon: '/icons/crypto/toncoin.svg', id: 'ton-addr', addr: 'UQCQG0tHsfyWQKII21MJuYvVwkRmfuXmZNAW-mHIr6FqLB8q' },
    { coin: 'XMR', icon: '/icons/crypto/monero.svg', id: 'xmr-addr', addr: '49DqcTdSUUiQXnBWFRanyeBJMFLuUF6Vu5tuPCZQ45rUC26TMkMjkxf56d47z25umxDhtn4apdSo6NWMX9wrQVY53RaqyYA' },
];

const COPY_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"></path><rect x="8" y="2" width="8" height="4" rx="1" ry="1"></rect></svg>';
const CHECK_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="#4CAF50" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>';

export default {
    title: 'VästtrafikT',

    render: async (container) => {
        container.innerHTML = `
            <div class="input-group">
                <i class="input-icon">🔍</i>
                <input type="text" class="input-field" placeholder="Sök..." id="stop-search" autofocus>
                <span class="input-clear" id="clear-search">✕</span>
            </div>
            <div id="results" class="search-results">
                <p class="text-secondary text-center">Börja skriv för att söka...</p>
            </div>

            <div class="donate-page">
                <p class="donate-intro text-secondary text-center">Gillar du appen? Stöd utvecklaren!</p>

                <div class="btn-container">
                    <a href="https://ko-fi.com/B0B11SS684" target="_blank" class="kofi-button">
                        <span class="kofitext">
                            <img src="/images/kofi-cup.png" class="kofiimg">Buy me a Coffee
                        </span>
                    </a>
                </div>

                <div class="donate-divider"></div>

                <div class="lambo-wrapper">
                    <button class="btn-lambo" id="lambo-btn">
                        <img src="/images/lambo-stor.png" class="lambo-car" alt="" onerror="this.style.display='none'">
                        <span>Buy me a Lambo</span>
                        ${WALLETS.map(w => `<img src="${w.icon}" class="lambo-coin">`).join('')}
                    </button>

                    <div class="wallet-popup" id="wallet-popup">
                        ${WALLETS.map(w => `
                            <div class="wallet-row">
                                <div class="coin-logo-container"><img src="${w.icon}" alt="${w.coin}"></div>
                                <input type="text" class="wallet-input" value="${w.addr}" readonly id="${w.id}">
                                <button class="copy-btn-wallet" data-input="${w.id}">${COPY_SVG}</button>
                            </div>
                        `).join('')}
                    </div>
                </div>
            </div>
        `;
    },

    setup: () => {
        const input = document.getElementById('stop-search');
        const clearBtn = document.getElementById('clear-search');
        const resultsContainer = document.getElementById('results');

        input.focus();

        let timeout;
        input.addEventListener('input', (e) => {
            clearTimeout(timeout);
            const query = e.target.value;

            if (query.length < 2) {
                resultsContainer.innerHTML = '<p class="text-secondary text-center">Börja skriv för att söka...</p>';
                return;
            }

            timeout = setTimeout(async () => {
                resultsContainer.innerHTML = '<div class="center-content"><div class="spinner"></div></div>';
                const results = await searchStops(query);
                renderResults(results, resultsContainer);
            }, 300);
        });

        clearBtn.addEventListener('click', () => {
            input.value = '';
            input.focus();
            resultsContainer.innerHTML = '<p class="text-secondary text-center">Börja skriv för att söka...</p>';
        });

        // Lambo toggle popup
        const lamboBtn = document.getElementById('lambo-btn');
        const popup = document.getElementById('wallet-popup');
        if (lamboBtn && popup) {
            lamboBtn.addEventListener('click', () => {
                popup.classList.toggle('open');
            });
        }

        // Copy buttons
        if (popup) {
            popup.querySelectorAll('.copy-btn-wallet').forEach(btn => {
                btn.addEventListener('click', (e) => {
                    e.stopPropagation();
                    const inputEl = document.getElementById(btn.dataset.input);
                    if (!inputEl) return;

                    navigator.clipboard.writeText(inputEl.value).then(() => {
                        btn.innerHTML = CHECK_SVG;
                        setTimeout(() => { btn.innerHTML = COPY_SVG; }, 1500);
                    }).catch(() => {
                        inputEl.select();
                        document.execCommand('copy');
                        btn.innerHTML = CHECK_SVG;
                        setTimeout(() => { btn.innerHTML = COPY_SVG; }, 1500);
                    });
                });
            });
        }
    }
};

function renderResults(results, container) {
    if (!results || results.length === 0) {
        container.innerHTML = '<p class="text-center">Inga träffar.</p>';
        return;
    }

    container.innerHTML = results.map(stop => `
        <div class="list-item" data-gid="${stop.gid}">
            <div class="list-icon">🚏</div>
            <div class="list-content">
                <div class="list-title">${stop.name}</div>
                <div class="list-subtitle">${stop.municipality || ''}</div>
            </div>
        </div>
    `).join('');

    container.querySelectorAll('.list-item[data-gid]').forEach(item => {
        item.addEventListener('click', () => {
            window.location.hash = `/departures/${item.dataset.gid}`;
        });
    });
}
