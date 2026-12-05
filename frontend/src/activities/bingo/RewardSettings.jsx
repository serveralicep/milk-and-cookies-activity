import React, {useState, useEffect} from 'react';
import {apiRequest} from '../../api.js';

const base = '/api/bingo/v2/studio/rewards';

const req = (path, method='GET', body) =>
    apiRequest(base + path, {method, body});

export default function RewardSettings() {

    const [settings, setSettings] = useState(null);
    const [roles, setRoles] = useState([]);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState('');
    const [notice, setNotice] = useState('');

    async function load() {

        setBusy(true);
        setError('');
        setNotice('');

        try {

            const result = await req('/settings');

            setSettings(result.settings);

            const available = await req('/roles');

            setRoles(available.roles);

        } catch (e) {

            setError(e.message);

        } finally {

            setBusy(false);
        }
    }

    useEffect(() => {
        load();
    }, []);

    function change(key, value) {

        setSettings(old => ({
            ...old,
            [key]: value
        }));
    }

    async function save(e) {

        e.preventDefault();

        setBusy(true);
        setError('');
        setNotice('');

        try {

            const result = await req(
                '/settings',
                'PATCH',
                {
                    enabled: settings.enabled,
                    reward_mode: settings.reward_mode || 'timed',
                    role_id: settings.role_id || null,
                    duration_hours: Number(
                        settings.duration_hours
                    ),
                    notify_members: settings.notify_members
                }
            );

            setSettings(result.settings);
            setNotice('Reward settings saved.');

        } catch (e) {

            setError(e.message);

        } finally {

            setBusy(false);
        }
    }

    return (
        <section className="bingo-reward-settings">

            <h3>Bingo Rewards</h3>

            <p>
                Automatically reward members for
                approved bingos across all collections.
            </p>

            {error && <p role="alert">{error}</p>}

            {notice && <p role="status">{notice}</p>}

            {!settings && (
                <button
                    disabled={busy}
                    onClick={load}
                >
                    {busy ? 'Loading...' : 'Retry'}
                </button>
            )}

            {settings && (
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
                            Enable automatic rewards
                        </label>

                        <label>
                            Reward role

                            <select
                                required={settings.enabled}
                                value={settings.role_id || ''}
                                onChange={e =>
                                    change(
                                        'role_id',
                                        e.target.value || null
                                    )
                                }
                            >

                                <option value="">
                                    Select a reward role
                                </option>

                                {settings.role_id &&
                                 !roles.some(
                                    r => r.id === settings.role_id
                                 ) && (
                                    <option
                                        value={settings.role_id}
                                        disabled
                                    >
                                        Current role unavailable
                                    </option>
                                )}

                                {roles.map(role => (
                                    <option
                                        key={role.id}
                                        value={role.id}
                                    >
                                        {role.name}
                                    </option>
                                ))}

                            </select>
                        </label>

                        <label>
                            Reward mode

                            <select
                                value={settings.reward_mode || 'timed'}
                                onChange={e =>
                                    change(
                                        'reward_mode',
                                        e.target.value
                                    )
                                }
                            >
                                <option value="exclusive">
                                    Exclusive Champion
                                </option>

                                <option value="timed">
                                    Timed Rewards
                                </option>

                                <option value="permanent">
                                    Permanent Rewards
                                </option>
                            </select>
                        </label>

                        {(settings.reward_mode || 'timed') === 'timed' && (
                            <label>
                                Reward duration (hours)

                                <input
                                    type="number"
                                    min="1"
                                    max="720"
                                    step="1"
                                    required
                                    value={settings.duration_hours}
                                    onChange={e =>
                                        change(
                                            'duration_hours',
                                            e.target.value
                                        )
                                    }
                                />
                            </label>
                        )}

                        <label>
                            <input
                                type="checkbox"
                                checked={settings.notify_members}
                                onChange={e =>
                                    change(
                                        'notify_members',
                                        e.target.checked
                                    )
                                }
                            />
                            Send private reward notifications
                        </label>

                        <hr />

                        {settings.reward_mode === 'exclusive' ? (
                            <>
                                <p>
                                    Only one member can hold the
                                    reward role at a time.
                                </p>

                                <p>
                                    The champion title never expires.
                                    It transfers when another member
                                    receives an approved bingo.
                                </p>

                                <p>
                                    If the current champion's approval
                                    is revoked, the latest remaining
                                    eligible winner becomes champion.
                                </p>
                            </>
                        ) : settings.reward_mode === 'permanent' ? (
                            <>
                                <p>
                                    Multiple members can hold the
                                    reward role indefinitely.
                                </p>

                                <p>
                                    Revoked approvals automatically
                                    recalculate reward eligibility.
                                </p>
                            </>
                        ) : (
                            <>
                                <p>
                                    New approved bingos automatically
                                    renew the reward duration.
                                </p>

                                <p>
                                    Each member has an independent
                                    reward expiration timer.
                                </p>

                                <p>
                                    Revoked approvals automatically
                                    recalculate reward eligibility.
                                </p>
                            </>
                        )}

                        <p>
                            Changing reward modes recalculates
                            eligibility using existing valid approvals
                            since rewards were enabled.
                        </p>

                        <button type="submit">
                            {busy
                                ? 'Saving...'
                                : 'Save reward settings'}
                        </button>

                    </fieldset>

                </form>
            )}

        </section>
    );
}
