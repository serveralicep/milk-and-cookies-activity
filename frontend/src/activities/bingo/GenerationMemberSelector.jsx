import React, {useState, useEffect} from 'react';
import {apiRequest} from '../../api.js';

export default function GenerationMemberSelector({
    collectionId,
    selected,
    onSelect,
    disabled,
    refreshKey
}) {

    const [members, setMembers] = useState([]);
    const [search, setSearch] = useState('');
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');
    const [retry, setRetry] = useState(0);

    useEffect(() => {

        let cancelled = false;

        async function load() {

            setLoading(true);
            setError('');

            try {

                const result = await apiRequest(
                    '/api/bingo/v2/studio/collections/' +
                    encodeURIComponent(collectionId) +
                    '/generation/members'
                );

                if (!cancelled) {
                    setMembers(result.members || []);
                }

            } catch (e) {

                if (!cancelled) {
                    setError(e.message);
                }

            } finally {

                if (!cancelled) {
                    setLoading(false);
                }
            }
        }

        load();

        return () => {
            cancelled = true;
        };

    }, [collectionId, refreshKey, retry]);

    const query = search.trim().toLowerCase();

    const filtered = members.filter(member =>
        [
            member.display_name,
            member.username,
            member.user_id
        ].some(value =>
            String(value || '')
                .toLowerCase()
                .includes(query)
        )
    );

    return (
        <div className="generation-member-selector">

            <label>
                Search members

                <input
                    type="search"
                    placeholder="Name, username or Discord ID"
                    value={search}
                    disabled={disabled}
                    onChange={e => setSearch(e.target.value)}
                />
            </label>

            {loading && <p>Loading members...</p>}

            {error && (
                <>
                    <p role="alert">{error}</p>

                    <button
                        type="button"
                        disabled={disabled}
                        onClick={() => setRetry(n => n + 1)}
                    >
                        Retry member lookup
                    </button>
                </>
            )}

            {!loading && !error && (
                <div className="generation-member-list">

                    {!filtered.length && (
                        <p>
                            {members.length
                                ? 'No matching members.'
                                : 'No participating members yet.'}
                        </p>
                    )}

                    {filtered.map(member => (

                        <button
                            type="button"
                            key={member.user_id}
                            className={
                                'generation-member-option' +
                                (selected === member.user_id
                                    ? ' selected'
                                    : '')
                            }
                            aria-pressed={
                                selected === member.user_id
                            }
                            disabled={disabled}
                            onClick={() =>
                                onSelect(member.user_id)
                            }
                        >

                            <span className="generation-member-avatar">

                                <span aria-hidden="true">
                                    {'\u2661'}
                                </span>

                                {member.avatar_url && (
                                    <img
                                        src={member.avatar_url}
                                        alt=""
                                        referrerPolicy="no-referrer"
                                        onError={e => {
                                            e.currentTarget.style.display =
                                                'none';
                                        }}
                                    />
                                )}

                            </span>

                            <span className="generation-member-info">

                                <strong>
                                    {member.display_name}
                                </strong>

                                <small>
                                    {member.username
                                        ? '@' + member.username
                                        : member.user_id}
                                </small>

                                <small>
                                    {member.enabled
                                        ? `${member.remaining} / ${member.maximum} generations remaining`
                                        : 'Unlimited generations'}
                                </small>

                            </span>

                            <span aria-hidden="true">
                                {selected === member.user_id
                                    ? '\u2665'
                                    : '\u2661'}
                            </span>

                        </button>

                    ))}

                </div>
            )}

        </div>
    );
}
