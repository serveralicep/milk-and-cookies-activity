
import { DiscordSDK } from "@discord/embedded-app-sdk";

let discordSdk = null;

let sdkReadyPromise = null;

let connectionPromise = null;


// ============================================================
// INITIALIZE REUSABLE DISCORD SDK
// ============================================================

async function getDiscordSDK() {

    const clientId = import.meta.env.VITE_DISCORD_CLIENT_ID;

    if (!clientId) {

        throw new Error(
            "Discord client ID is not configured."
        );

    }

    if (!discordSdk) {

        discordSdk = new DiscordSDK(clientId);

    }

    if (!sdkReadyPromise) {

        sdkReadyPromise = discordSdk.ready();

    }

    await sdkReadyPromise;

    return discordSdk;

}


// ============================================================
// INITIALIZE DISCORD AUTHORIZATION
// ============================================================

async function initializeDiscord() {

    const clientId = import.meta.env.VITE_DISCORD_CLIENT_ID;

    const sdk = await getDiscordSDK();


// ============================================================
// AUTHORIZE MEMBER
// ============================================================

    const { code } = await sdk.commands.authorize({

        client_id: clientId,

        response_type: "code",

        state: "",

        prompt: "none",

        scope: [
            "identify",
            "guilds.members.read"
        ]

    });

    if (!code) {

        throw new Error(
            "Discord did not return an authorization code."
        );

    }


// ============================================================
// EXCHANGE AUTHORIZATION CODE
// ============================================================

    const response = await fetch("/api/auth/token", {

        method: "POST",

        headers: {
            "Content-Type": "application/json"
        },

        body: JSON.stringify({
            code
        }),

        cache: "no-store",

        redirect: "error"

    });

    const data = await response.json().catch(
        () => null
    );

    if (!response.ok) {

        throw new Error(

            typeof data?.detail === "string"

                ? data.detail

                : "Discord authorization failed."

        );

    }

    const access_token = data?.access_token;

    if (
        typeof access_token !== "string" ||
        !access_token
    ) {

        throw new Error(
            "Discord did not return a valid access token."
        );

    }


// ============================================================
// AUTHENTICATE MEMBER
// ============================================================

    const auth = await sdk.commands.authenticate({

        access_token

    });

    if (!auth?.user?.id) {

        throw new Error(
            "Unable to authenticate Discord member."
        );

    }


// ============================================================
// RETURN DISCORD SESSION
// ============================================================

    return {

        sdk,

        user: auth.user,

        accessToken: access_token,

        guildId: sdk.guildId,

        channelId: sdk.channelId

    };

}


// ============================================================
// REUSABLE AUTHORIZATION SESSION
// ============================================================

export function connectDiscord() {

    if (!connectionPromise) {

        const pending = initializeDiscord().catch(
            error => {

                if (connectionPromise === pending) {

                    connectionPromise = null;

                }

                throw error;

            }
        );

        connectionPromise = pending;

    }

    return connectionPromise;

}


// ============================================================
// RESET DISCORD AUTHORIZATION
// ============================================================

export function resetDiscordConnection() {

    connectionPromise = null;

}
