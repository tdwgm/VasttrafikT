export class TelegramService {
    constructor() {
        this.webApp = window.Telegram?.WebApp;
        this.isTelegram = !!this.webApp?.initData;
    }

    ready() {
        if (this.isTelegram) {
            this.webApp.ready();
            this.webApp.expand(); // Expandera till fullskärm på mobil
            this.syncTheme();

            // Lyssna på temaförändringar
            this.webApp.onEvent('themeChanged', () => this.syncTheme());
        } else {
            console.log('Running in browser mode (not Telegram)');
            document.body.classList.remove('telegram-theme');
        }
    }

    syncTheme() {
        if (!this.isTelegram) return;

        document.body.classList.add('telegram-theme');
        const theme = this.webApp.themeParams;
        if (theme) {
            // Sätt CSS-variabler baserat på Telegrams tema
            document.documentElement.style.setProperty('--tg-theme-bg-color', theme.bg_color);
            document.documentElement.style.setProperty('--tg-theme-text-color', theme.text_color);
            document.documentElement.style.setProperty('--tg-theme-hint-color', theme.hint_color);
            document.documentElement.style.setProperty('--tg-theme-link-color', theme.link_color);
            document.documentElement.style.setProperty('--tg-theme-button-color', theme.button_color);
            document.documentElement.style.setProperty('--tg-theme-button-text-color', theme.button_text_color);
            document.documentElement.style.setProperty('--tg-theme-secondary-bg-color', theme.secondary_bg_color);
        }
    }

    // Main Button (Bottom Action Button)
    setMainButton(text, callback, isVisible = true) {
        if (!this.isTelegram) return;

        const btn = this.webApp.MainButton;
        btn.setText(text);

        if (isVisible) {
            btn.show();
        } else {
            btn.hide();
        }

        btn.onClick(callback);
    }

    hideMainButton() {
        if (this.isTelegram) this.webApp.MainButton.hide();
    }

    // Back Button (Header Back Arrow)
    setBackButton(callback) {
        if (!this.isTelegram) return;

        const btn = this.webApp.BackButton;
        btn.show();
        btn.onClick(callback);
    }

    hideBackButton() {
        if (this.isTelegram) this.webApp.BackButton.hide();
    }

    // Feedback
    hapticImpact(style = 'light') { // light, medium, heavy, rigid, soft
        if (this.isTelegram) this.webApp.HapticFeedback.impactOccurred(style);
    }

    hapticNotification(type = 'success') { // error, success, warning
        if (this.isTelegram) this.webApp.HapticFeedback.notificationOccurred(type);
    }

    close() {
        if (this.isTelegram) this.webApp.close();
    }
}

export const telegram = new TelegramService();
