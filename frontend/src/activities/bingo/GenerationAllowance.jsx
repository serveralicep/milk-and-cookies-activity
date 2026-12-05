import React from 'react';

export default function GenerationAllowance({
    allowance,
    now,
    initial = false
}) {

    if (!allowance || !allowance.enabled) {
        return null;
    }

    const remaining = allowance.remaining;
    const maximum = allowance.max_generations;

    const free = initial && allowance.first_card_free;

    const seconds = allowance.next_reset_at
        ? Math.max(
            0,
            Math.ceil(
                (Date.parse(allowance.next_reset_at) - now) / 1000
            )
        )
        : 0;

    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    const secs = seconds % 60;

    const countdown = hours > 0
        ? `${hours}h ${minutes}m`
        : minutes > 0
            ? `${minutes}m ${secs}s`
            : `${secs}s`;

    return (
        <section className="generation-allowance">

            <h3>Card Generation</h3>

            {allowance.show_remaining && (
                <>
                    <strong className="generation-count">
                        {remaining} / {maximum}
                    </strong>

                    {maximum <= 10 && (
                        <div
                            className="generation-hearts"
                            aria-hidden="true"
                        >
                            {Array.from(
                                {length: maximum},
                                (_, i) => (
                                    <span key={i}>
                                        {i < remaining
                                            ? '\u2665'
                                            : '\u2661'}
                                    </span>
                                )
                            )}
                        </div>
                    )}

                    <small>Generations remaining</small>
                </>
            )}

            {free && (
                <p>Your first card is free.</p>
            )}

            {allowance.show_reset_time &&
             allowance.next_reset_at && (
                <p>
                    {seconds > 0
                        ? `Next generation in ${countdown}`
                        : 'Refreshing allowance...'}
                </p>
            )}

            {!allowance.can_generate && !free && (
                <p>
                    Generation limit reached.
                    {!initial &&
                        ' You can continue playing your current card.'}
                </p>
            )}

        </section>
    );
}
