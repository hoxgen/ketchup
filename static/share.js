document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('.share-btn').forEach(btn => {
        btn.addEventListener('click', async () => {
            const url = btn.dataset.url;
            const title = btn.dataset.title;

            if (navigator.share) {
                try {
                    await navigator.share({ title, url });
                } catch (e) {
                    // User cancelled — ignore
                }
            } else if (navigator.clipboard) {
                await navigator.clipboard.writeText(url);
                btn.textContent = 'Copied!';
                setTimeout(() => { btn.textContent = 'Share'; }, 2000);
            }
        });
    });
});
