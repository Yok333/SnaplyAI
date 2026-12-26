-- Plugin data for Lightroom Classic.
-- This file tells Lightroom the plugin name and which script to use.

return {
    LrSdkVersion = 6.0,
    LrSdkMinimumVersion = 6.0,
    LrToolkitIdentifier = 'com.francisco.publicarinstagram',
    LrPluginName = 'LightSeeAI — SHOOT · SIGN · SHARE',
    VERSION = { major = 1, minor = 0, revision = 0 },

    LrExportFilterProvider = {
        title = 'LightSeeAI: open the app',
        file = 'PublicarEnInstagram.lua',
    },
}
