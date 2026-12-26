-- PublicarInstagram.lua
-- Acción de exportación de Lightroom Classic.
-- Cuando Lightroom termina de exportar, abre "LightSeeAI.exe"
-- con las fotos ya cargadas.

local LrDialogs = import 'LrDialogs'
local LrFileUtils = import 'LrFileUtils'
local LrLogger = import 'LrLogger'
local LrPathUtils = import 'LrPathUtils'
local LrShell = import 'LrShell'
local LrTasks = import 'LrTasks'

local logger = LrLogger('PublicarEnInstagram')
logger:enable('logfile')

local NOMBRE_EXE = 'LightSeeAI.exe'

-- Limpia espacios, comillas y la marca de orden de bytes.
local function limpiar(texto)
    if not texto then
        return ''
    end
    texto = texto:gsub('^\239\187\191', '')
    texto = texto:gsub('^%s+', '')
    texto = texto:gsub('%s+$', '')
    texto = texto:gsub('"', '')
    return texto
end

local function esArchivo(ruta)
    if not ruta or ruta == '' then
        return false
    end
    local ok, tipo = LrTasks.pcall(function()
        return LrFileUtils.exists(ruta)
    end)
    return ok and tipo == 'file'
end

local function archivoRuta()
    return LrPathUtils.child(_PLUGIN.path, 'ruta_app.txt')
end

-- Lee la ruta del .exe desde ruta_app.txt.
local function leerRuta()
    local archivo = archivoRuta()
    if not LrFileUtils.exists(archivo) then
        return nil
    end
    local ok, contenido = LrTasks.pcall(function()
        return LrFileUtils.readFile(archivo)
    end)
    if not ok or not contenido then
        return nil
    end
    return limpiar(contenido)
end

-- Si ruta_app.txt no sirve, busca el .exe en carpetas conocidas.
local function buscarExe()
    local carpetas = { _PLUGIN.path, LrPathUtils.parent(_PLUGIN.path) }

    local function agregar(nombre)
        local ok, carpeta = LrTasks.pcall(function()
            return LrPathUtils.getStandardFilePath(nombre)
        end)
        if ok and carpeta then
            carpetas[#carpetas + 1] = carpeta
        end
    end

    agregar('desktop')
    agregar('documents')
    agregar('downloads')
    -- App instalada para el usuario actual.
    local datosUsuario = os.getenv('LOCALAPPDATA')
    if datosUsuario then
        carpetas[#carpetas + 1] = LrPathUtils.child(
            LrPathUtils.child(datosUsuario, 'Programs'), 'LightSeeAI'
        )
    end

    for _, carpeta in ipairs(carpetas) do
        local ruta = LrPathUtils.child(carpeta, NOMBRE_EXE)
        if esArchivo(ruta) then
            return ruta
        end
    end
    return nil
end

local function avisarSinPrograma()
    local archivo = archivoRuta()
    LrDialogs.message(
        'Publish to Instagram',
        'No app was chosen, so Lightroom cannot open it.\n\n'
            .. 'Next time, choose "' .. NOMBRE_EXE .. '" in the dialog.\n\n'
            .. 'You can also type the path by hand in this file:\n'
            .. archivo .. '\n\n'
            .. 'Example of one line:\n'
            .. 'C:\\Users\\YourName\\Desktop\\' .. NOMBRE_EXE,
        'warning'
    )
    LrShell.revealInShell(archivo)
end

-- Abre el diálogo para elegir el .exe. Devuelve la ruta o nil.
local function pedirRuta()
    local args = {
        title = 'Choose the app: ' .. NOMBRE_EXE,
        prompt = 'Use this program',
        canChooseFiles = true,
        canChooseDirectories = false,
        allowsMultipleSelection = false,
        fileTypes = { 'exe' },
    }

    local ok, resultado = LrTasks.pcall(function()
        return LrDialogs.runOpenPanel(args)
    end)

    if not ok then
        -- Segundo intento sin filtro de tipo, por si el sistema lo rechaza.
        args.fileTypes = nil
        ok, resultado = LrTasks.pcall(function()
            return LrDialogs.runOpenPanel(args)
        end)
    end

    if not ok or resultado == nil then
        logger:info('The dialog was cancelled or cannot open.')
        return nil
    end

    if type(resultado) == 'string' then
        return limpiar(resultado)
    end
    if type(resultado) == 'table' then
        return limpiar(resultado[1])
    end
    return nil
end

-- Guarda la ruta en ruta_app.txt para la próxima vez.
local function guardarRuta(ruta)
    local archivo = archivoRuta()
    local ok, guardado = LrTasks.pcall(function()
        return LrFileUtils.writeFile(archivo, ruta .. '\r\n')
    end)
    if ok and guardado then
        logger:info('Path saved: ' .. ruta)
        return true
    end

    local manejador = io.open(archivo, 'wb')
    if not manejador then
        logger:error('Could not write ruta_app.txt')
        return false
    end
    manejador:write(ruta, '\r\n')
    manejador:close()
    logger:info('Path saved with io.open: ' .. ruta)
    return true
end

-- Abre la app con la lista de fotos. No bloquea a Lightroom.
local function abrirApp(rutas)
    local exe = leerRuta()
    if not esArchivo(exe) then
        exe = buscarExe()
    end

    if not esArchivo(exe) then
        exe = pedirRuta()
        if esArchivo(exe) then
            guardarRuta(exe)
        else
            exe = nil
        end
    end

    if not esArchivo(exe) then
        logger:error('The app was not found.')
        avisarSinPrograma()
        return
    end

    local ok, error = LrTasks.pcall(function()
        LrShell.openPathsViaCommandLine(rutas, exe)
    end)
    if ok then
        logger:info('App opened with ' .. tostring(#rutas) .. ' photo(s).')
        return
    end

    logger:warn('openPathsViaCommandLine failed: ' .. tostring(error))

    local comando = 'start "" "' .. exe .. '"'
    for _, ruta in ipairs(rutas) do
        comando = comando .. ' "' .. ruta .. '"'
    end
    local codigo = LrTasks.execute(comando)
    if codigo ~= 0 then
        logger:error('The command ended with code ' .. tostring(codigo))
        LrDialogs.message(
            'Publish to Instagram',
            'The app could not open. Check the path in ruta_app.txt.',
            'critical'
        )
    end
end

local PublicarEnInstagram = {}

function PublicarEnInstagram.postProcessRenderedPhotos(functionContext, filterContext)
    local rutas = {}

    -- Lightroom entrega dos valores por foto; se usa el primero disponible.
    for primero, segundo in filterContext:renditions() do
        local rendition = primero or segundo
        local listo, ruta = false, nil
        if rendition ~= nil then
            listo, ruta = rendition:waitForRender()
        end
        if listo and esArchivo(ruta) then
            rutas[#rutas + 1] = ruta
        else
            logger:warn('The photo could not be prepared: ' .. tostring(ruta))
        end
    end

    if #rutas == 0 then
        LrDialogs.message(
            'Publish to Instagram',
            'Lightroom exported no photos.',
            'warning'
        )
        return
    end

    logger:info('Photos exported: ' .. tostring(#rutas))
    abrirApp(rutas)
end

return PublicarEnInstagram
