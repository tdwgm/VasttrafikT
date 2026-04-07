const HISTORY_KEY = 'vtt_history';

export const getHistory = () => {
    try {
        return JSON.parse(localStorage.getItem(HISTORY_KEY)) || [];
    } catch {
        return [];
    }
}

export const addHistory = (stop) => {
    let history = getHistory();
    // Exclude current stop if exists
    history = history.filter(h => h.gid !== stop.gid);
    // Add to front
    history.unshift(stop);
    // Limit
    if (history.length > 5) history.pop();

    localStorage.setItem(HISTORY_KEY, JSON.stringify(history));
}
