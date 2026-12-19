-- Retrouve un chant par son titre dans les dossiers « chants* » et le met en forme.
-- Format des fichiers .txt :
--   * une ligne vide sépare les blocs ;
--   * un bloc commençant par « R. » est un refrain (gras, précédé de ℟) ;
--   * tout autre bloc est un couplet, numéroté, suivi de ℟ si le chant a un refrain.

local accents = {
  ["à"]="a", ["â"]="a", ["ä"]="a", ["á"]="a", ["À"]="a", ["Â"]="a",
  ["ç"]="c", ["Ç"]="c",
  ["é"]="e", ["è"]="e", ["ê"]="e", ["ë"]="e", ["É"]="e", ["È"]="e", ["Ê"]="e", ["Ë"]="e",
  ["î"]="i", ["ï"]="i", ["í"]="i", ["Î"]="i", ["Ï"]="i",
  ["ô"]="o", ["ö"]="o", ["ó"]="o", ["Ô"]="o",
  ["ù"]="u", ["û"]="u", ["ü"]="u", ["ú"]="u", ["Ù"]="u", ["Û"]="u",
  ["œ"]="oe", ["Œ"]="oe", ["æ"]="ae", ["Æ"]="ae",
}

-- « Réjouis-toi_Jérusalem » et « rejouis toi, jerusalem » donnent la même clé
local function cle(titre)
  for accent, lettre in pairs(accents) do titre = titre:gsub(accent, lettre) end
  return (titre:lower():gsub("[^a-z0-9]", ""))
end

local function lire(chemin)
  local fichier = assert(io.open(chemin, "r"))
  local texte = fichier:read("*a"):gsub("^\239\187\191", ""):gsub("\r\n?", "\n")
  fichier:close()
  return texte
end

local function signaler(message)
  tex.error(message)
  tex.sprint("{\\bfseries\\Large ERREUR DE CHANT (voir le journal)}\\par ")
end

local function trouver(titre)
  local cherche, trouves = cle(titre), {}
  for dossier in lfs.dir(".") do
    if dossier:match("^chants") and lfs.attributes(dossier, "mode") == "directory" then
      for nom in lfs.dir(dossier) do
        local base = nom:match("^(.*)%.txt$")
        if base and cle(base) == cherche then
          table.insert(trouves, dossier .. "/" .. nom)
        end
      end
    end
  end
  table.sort(trouves)
  if #trouves == 0 then
    signaler("Chant introuvable : " .. titre)
    return
  end
  for i = 2, #trouves do
    if lire(trouves[i]) ~= lire(trouves[1]) then
      signaler("Deux versions differentes du chant : " .. trouves[1] .. " et " .. trouves[i])
      return
    end
  end
  return trouves[1]
end

local function decouper(texte)
  local blocs, bloc = {}, nil
  for ligne in (texte .. "\n"):gmatch("(.-)\n") do
    ligne = ligne:match("^%s*(.-)%s*$")
    if ligne == "" then
      bloc = nil
    else
      if not bloc then
        bloc = { lignes = {} }
        table.insert(blocs, bloc)
        local reste = ligne:match("^R%.%s*(.*)$")
        if reste then
          bloc.refrain, ligne = true, reste
        end
      end
      if ligne ~= "" then table.insert(bloc.lignes, ligne) end
    end
  end
  return blocs
end

-- choix : numéros des couplets voulus, par exemple "1,3" (vide = tous)
-- cotes : true pour placer les couplets deux par deux, côte à côte
return function(titre, choix, cotes)
  local chemin = trouver(titre)
  if not chemin then return end
  texio.write_nl("Chant « " .. titre .. " » : " .. chemin)

  local refrains, couplets, ordre, avecRefrain = {}, {}, {}, false
  for _, b in ipairs(decouper(lire(chemin))) do
    if b.refrain then
      avecRefrain = true
    else
      table.insert(couplets, b)
    end
    table.insert(ordre, b)
  end

  local voulus
  if choix:match("%d") then
    voulus = {}
    for n in choix:gmatch("%d+") do
      local couplet = couplets[tonumber(n)]
      if couplet then
        voulus[couplet] = true
      else
        signaler("Couplet " .. n .. " absent du chant : " .. titre)
      end
    end
  end

  local function mettreEnForme(b)
    local corps = table.concat(b.lignes, "\\endgraf ")
    if b.refrain then
      return "{\\bfseries\\Rbar " .. corps .. "}"
    end
    return "\\coupnbre " .. corps .. (avecRefrain and "~\\Rbar " or "")
  end

  local sortie, attente = {}, nil
  local function ajouter(morceau)
    if #sortie > 0 then table.insert(sortie, "\\espparaph ") end
    table.insert(sortie, morceau)
  end
  local function vider()
    if attente then
      ajouter("\\vis{0.5}{\\raggedright " .. attente .. "}{}")
      attente = nil
    end
  end

  for _, b in ipairs(ordre) do
    if b.refrain then
      vider()
      ajouter(mettreEnForme(b) .. "\\endgraf ")
    elseif not voulus or voulus[b] then
      if not cotes then
        ajouter(mettreEnForme(b) .. "\\endgraf ")
      elseif attente then
        ajouter("\\vis{0.5}{\\raggedright " .. attente .. "}{\\raggedright " .. mettreEnForme(b) .. "}")
        attente = nil
      else
        attente = mettreEnForme(b)
      end
    end
  end
  vider()
  tex.sprint(table.concat(sortie))
end
