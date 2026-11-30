
import {
    connectDiscord,
    resetDiscordConnection
} from "./discord.js";



// ============================================================
// AUTHENTICATION RECOVERY
// ============================================================

let recoveryPromise = null;

async function recoverDiscordConnection(expiredToken) {

    if (!recoveryPromise) {

        recoveryPromise = (async () => {

            const currentSession = await connectDiscord();

            if (
                currentSession.accessToken !== expiredToken
            ) {

                return currentSession;

            }

            resetDiscordConnection();

            return await connectDiscord();

        })().finally(() => {

            recoveryPromise = null;

        });

    }

    return await recoveryPromise;

}


// ============================================================
// AUTHENTICATED API REQUEST
// ============================================================

export async function apiRequest(
    path,
    {
        method = "GET",
        body = undefined
    } = {}
) {

    if (
        typeof path !== "string" ||
        !path.startsWith("/api/") ||
        path.includes("\\") ||
        path.split("/").includes("..")
    ) {

        throw new Error(
            "Invalid API request path."
        );

    }

    let session = await connectDiscord();

    const originalGuildId = session.guildId;

    const originalUserId = session.user?.id;

    for (let attempt = 0; attempt < 2; attempt++) {

        if (!session.guildId) {

            throw new Error(
                "Please open this Activity inside a Discord server."
            );

        }

        if (!session.accessToken) {

            throw new Error(
                "Discord authorization is missing."
            );

        }

        const response = await fetch(path, {

            method,

            headers: {

                "Content-Type": "application/json",

                "Authorization":
                    `Bearer ${session.accessToken}`,

                "X-Guild-ID":
                    session.guildId

            },

            body: body === undefined
                ? undefined
                : JSON.stringify(body),

            cache: "no-store",

            redirect: "error"

        });

        const data = await response.json().catch(
            () => null
        );

        // Recover expired authorization once.

        if (
            response.status === 401 &&
            attempt === 0
        ) {

            try {

                session = await recoverDiscordConnection(
                    session.accessToken
                );

            } catch {

                throw new Error(
                    "Unable to reconnect to Discord. " +
                    "Please reopen the Activity."
                );

            }

            if (
                session.guildId !== originalGuildId ||
                session.user?.id !== originalUserId
            ) {

                throw new Error(
                    "Your Discord session has changed. " +
                    "Please reopen the Activity."
                );

            }

            // Never automatically repeat a publication.

            if (path === "/api/bingo/publish") {

                throw new Error(
                    "Discord authorization has been restored. " +
                    "Please review your card before publishing again."
                );

            }

            continue;

        }

        if (!response.ok) {

            throw new Error(

                typeof data?.detail === "string"

                    ? data.detail

                    : `Request failed (${response.status}).`

            );

        }

        return data;

    }

    throw new Error(
        "Discord authorization could not be restored."
    );

}

// ============================================================
// BINGO API
// ============================================================

export const bingoAPI = {

    getCard() {

        return apiRequest(
            "/api/bingo/card"
        );

    },

    generateCard() {

        return apiRequest(
            "/api/bingo/card",
            {
                method: "POST"
            }
        );

    },
    
regenerateCard(cardId) {

    return apiRequest(
        "/api/bingo/card/regenerate",
        {
            method: "POST",

            body: {
                card_id: cardId
            }
        }
    );

},


    
    setSquare(index, completed, cardId) {

        return apiRequest(
            "/api/bingo/square",
            {
                method: "POST",

                body: {
                    index,
                    completed,
                    card_id: cardId
                }
            }
        );

    },


    getLeaderboard() {

        return apiRequest(
            "/api/bingo/leaderboard"
        );

    },

    publishCard(cardId) {

        return apiRequest(
            "/api/bingo/publish",
            {
                method: "POST",

                body: {
                    card_id: cardId
                }
            }
        );

    }

};
