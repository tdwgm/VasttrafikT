import { TelegramService } from './telegram.js';
import * as api from './api.js';

// Views
import searchView from './views/search.js';
import departuresView from './views/departures.js';
import journeyView from './views/journey.js';
import donateView from './views/donate.js';

const telegram = new TelegramService();

// State
const state = {
    currentView: null,
    params: {},
    history: []
};

// Routes map hashes to view modules
const routes = {
    '/': searchView,
    '/search': searchView,
    '/departures': departuresView,
    '/journey': journeyView,
    '/donate': donateView
};

// Main App Controller
class App {
    constructor() {
        this.container = document.getElementById('main-content');
        this.headerTitle = document.getElementById('view-title');
        this.headerSubtitle = document.querySelector('.header-subtitle');
        this.tabBar = document.getElementById('tab-bar');

        // Init Telegram
        telegram.ready();

        // Routing
        window.addEventListener('hashchange', () => this.handleRoute());
        window.addEventListener('load', () => this.handleRoute());
    }

    async handleRoute() {
        const hash = window.location.hash.slice(1) || '/';
        const [path, queryString] = hash.split('?');

        // Parse Query Params
        const urlParams = new URLSearchParams(queryString);
        this.params = Object.fromEntries(urlParams.entries());

        // Find view
        let view = routes[path];

        // Dynamic route matching (e.g. /departures/123)
        if (!view) {
            if (path.startsWith('/departures/')) {
                view = departuresView;
                this.params.gid = path.split('/')[2];
            }
        }

        if (!view) {
            console.error('Route not found:', path);
            window.location.hash = '/';
            return;
        }

        // Cleanup old view
        if (this.currentView && this.currentView.cleanup) {
            this.currentView.cleanup();
        }

        // Render new view
        this.currentView = view;
        state.currentView = path;

        // Update UI
        this.updateHeader(view.title);
        this.updateTabs(path);

        // Start loading
        this.container.innerHTML = '<div class="center-content"><div class="spinner"></div></div>';

        try {
            await view.render(this.container, this.params);
            if (view.setup) view.setup(this.params);
        } catch (error) {
            console.error('Render error:', error);
            this.container.innerHTML = `<div class="error-msg">Något gick fel:<br>${error.message}</div>`;
        }
    }

    updateHeader(title) {
        if (title) {
            this.headerTitle.textContent = title;
        }

        // Show subtitle only on main search view
        const isMainView = title === 'VästtrafikT';
        if (this.headerSubtitle) {
            this.headerSubtitle.classList.toggle('hidden', !isMainView);
        }

        // Handle Back Button
        if (window.location.hash !== '' && window.location.hash !== '#/') {
            telegram.setBackButton(() => window.history.back());
        } else {
            telegram.hideBackButton();
        }
    }

    updateTabs(path) {
        // Highlight active tab
        document.querySelectorAll('.tab-link').forEach(link => {
            link.classList.remove('active');
            if (link.getAttribute('href') === `#${path}`) {
                link.classList.add('active');
            }
        });

        // Hide tab bar on specific views if needed (e.g. detailed view)
        // this.tabBar.classList.toggle('hidden', path.includes('/departures/'));
    }
}

// Start App
const app = new App();
export default app;
