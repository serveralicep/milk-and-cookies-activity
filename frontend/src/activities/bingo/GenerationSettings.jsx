import React, {useState, useEffect, useRef} from 'react';
import {apiRequest} from '../../api.js';
import GenerationMemberSelector from './GenerationMemberSelector.jsx';
import './GenerationMemberSelector.css';

export default function GenerationSettings({collectionId}) {

    const base =
        '/api/bingo/v2/studio/collections/' +
        encodeURIComponent(collectionId) +
        '/generation';

    const req = (path, method='GET', body) =>
        apiRequest(base + path, {method, body});

    const [settings, setSettings] = useState(null);
    const [userId, setUserId] = useState('');
    const [memberRefresh, setMemberRefresh] = useState(0);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState('');
    const [notice, setNotice] = useState('');
    const [confirmReset, setConfirmReset] = useState(false);

    const lock = useRef(false);

    async function run(fn) {

        if (lock.current) return;

        lock.current = true;
        setBusy(true);
        setError('');
        setNotice('');

        try {

            await fn();

        } catch (e) {

            setError(e.message);

        } finally {

            lock.current = false;
            setBusy(false);
        }
    }

    function load() {

        return run(async () => {

            const result = await req('/settings');

            setSettings(result.settings);
        });
    }

    useEffect(() => {

        load();

    }, [collectionId]);

    function change(key, value) {

        setSettings(old => ({
            ...old,
            [key]: value
        }));
    }

    async function save(e) {

        e.preventDefault();

        await run(async () => {

            const result = await req(
                '/settings',
                'PATCH',
                {
                    enabled: settings.enabled,
                    max_generations: Number(
                        settings.max_generations
                    ),
                    reset_hours: Number(
                        settings.reset_hours
                    ),
                    reset_mode: settings.reset_mode,
                    first_card_free: settings.first_card_free,
                    show_remaining: settings.show_remaining,
                    show_reset_time: settings.show_reset_time
                }
            );

            setSettings(result.settings);
            setNotice('Card generation settings saved.');
            setMemberRefresh(n => n + 1);
        });
    }

    async function resetMember() {

        setConfirmReset(false);

        await run(async () => {

            await req(
                '/reset',
                'POST',
                {
                    user_id: userId.trim()
                }
            );

            setNotice('Member generation allowance restored.');
            setMemberRefresh(n => n + 1);
            setUserId('');
        });
    }

    return (
        <section className="bingo-reward-settings">

            <h3>Card Generation</h3>

            <p>
                Customize how often members can generate
                new Bingo cards in this collection.
            </p>

            {error && <p role="alert">{error}</p>}

            {notice && <p role="status">{notice}</p>}

            {!settings && (
                <button
                    type="button"
                    disabled={busy}
                    onClick={load}
                >
                    {busy ? 'Loading...' : 'Retry'}
                </button>
            )}

            {settings && (
                <>
                    <form onSubmit={save}>

                        <fieldset disabled={busy}>

                            <label>
                                <input
                                    type="checkbox"
                                    checked={settings.enabled}
                                    onChange={e =>
                                        change(
                                            'enabled',
                                            e.target.checked
                                        )
                                    }
                                />
                                Enable card generation limits
                            </label>

                            {settings.enabled && (
                                <>
                                    <label>
                                        Maximum generations

                                        <input
                                            type="number"
                                            min="1"
                                            max="100"
                                            step="1"
                                            required
                                            value={settings.max_generations}
                                            onChange={e =>
                                                change(
                                                    'max_generations',
                                                    e.target.value
                                                )
                                            }
                                        />
                                    </label>

                                    <label>
                                        Reset interval (hours)

                                        <input
                                            type="number"
                                            min="1"
                                            max="720"
                                            step="1"
                                            required
                                            value={settings.reset_hours}
                                            onChange={e =>
                                                change(
                                                    'reset_hours',
                                                    e.target.value
                                                )
                                            }
                                        />
                                    </label>

                                    <label>
                                        Reset method

                                        <select
                                            value={settings.reset_mode}
                                            onChange={e =>
                                                change(
                                                    'reset_mode',
                                                    e.target.value
                                                )
                                            }
                                        >
                                            <option value="rolling">
                                                Rolling reset
                                            </option>

                                            <option value="fixed">
                                                Fixed interval reset
                                            </option>
                                        </select>
                                    </label>

                                    <p>
                                        {settings.reset_mode === 'rolling'
                                            ? 'Each used generation becomes available again after the selected interval.'
                                            : 'All allowances reset together at regular intervals after activation.'}
                                    </p>

                                    <label>
                                        <input
                                            type="checkbox"
                                            checked={settings.first_card_free}
                                            onChange={e =>
                                                change(
                                                    'first_card_free',
                                                    e.target.checked
                                                )
                                            }
                                        />
                                        First card is free
                                    </label>

                                    <label>
                                        <input
                                            type="checkbox"
                                            checked={settings.show_remaining}
                                            onChange={e =>
                                                change(
                                                    'show_remaining',
                                                    e.target.checked
                                                )
                                            }
                                        />
                                        Show remaining generations
                                    </label>

                                    <label>
                                        <input
                                            type="checkbox"
                                            checked={settings.show_reset_time}
                                            onChange={e =>
                                                change(
                                                    'show_reset_time',
                                                    e.target.checked
                                                )
                                            }
                                        />
                                        Show next reset time
                                    </label>
                                </>
                            )}

                            <hr />

                            <h4>Allowance Preview</h4>

                            <p>
                                {settings.enabled
                                    ? `${settings.max_generations} generations every ${settings.reset_hours} hours`
                                    : 'Unlimited generations'}
                            </p>

                            {settings.enabled && (
                                <p>
                                    {settings.first_card_free
                                        ? 'The initial card does not count toward the limit.'
                                        : 'The initial card counts toward the limit.'}
                                </p>
                            )}

                            <button type="submit">
                                {busy
                                    ? 'Please wait...'
                                    : 'Save generation settings'}
                            </button>

                        </fieldset>

                    </form>

                    <hr />

                    <h3>Reset Member Allowance</h3>

                    <p>
                        Restore a member's generation allowance
                        without removing their current card,
                        progress or approved bingos.
                    </p>

                    <fieldset disabled={busy}>

                        <GenerationMemberSelector
                            collectionId={collectionId}
                            selected={userId}
                            disabled={busy || confirmReset}
                            refreshKey={memberRefresh}
                            onSelect={id => {
                                setUserId(id);
                                setConfirmReset(false);
                            }}
                        />

                        <label>
                            Discord User ID (manual entry)

                            <input
                                type="text"
                                inputMode="numeric"
                                placeholder="Enter member ID"
                                value={userId}
                                onChange={e => {
                                    setUserId(e.target.value);
                                    setConfirmReset(false);
                                }}
                            />
                        </label>

                        {!confirmReset ? (
                            <button
                                type="button"
                                disabled={!/^[0-9]{17,20}$/.test(userId.trim())}
                                onClick={() => setConfirmReset(true)}
                            >
                                Reset allowance
                            </button>
                        ) : (
                            <>
                                <p>
                                    Restore the full allowance
                                    for member {userId.trim()}?
                                </p>

                                <button
                                    type="button"
                                    onClick={resetMember}
                                >
                                    Confirm reset
                                </button>

                                <button
                                    type="button"
                                    onClick={() => setConfirmReset(false)}
                                >
                                    Cancel
                                </button>
                            </>
                        )}

                    </fieldset>
                </>
            )}

        </section>
    );
}
