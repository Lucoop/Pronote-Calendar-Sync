/* Données fictives des composants iOS de la page projet (<ios-calendar>,
   <ios-notification>). À modifier ici : rien n'est écrit en dur ailleurs.

   Les cours sont au format de Cloche (matière telle que Pronote l'écrit, en
   majuscules ; salle ; étiquette de cours spécial ; annulé ou non). Les titres
   affichés sont calculés comme dans le calendrier .ics (voir ios-calendar.js,
   qui reprend les règles de cloche/ical.py). */
window.IOS_DEMO = {
  year: 2026,
  month: 12,                 // décembre
  today: "2026-12-15",
  // Semaine type, décembre 2026 (vacances à partir du 19)
  days: {
    "2026-12-01": "mar", "2026-12-02": "mer", "2026-12-03": "jeu", "2026-12-04": "ven",
    "2026-12-07": "lun", "2026-12-08": "mar+", "2026-12-09": "mer-", "2026-12-10": "jeu10", "2026-12-11": "ven+",
    "2026-12-14": "lun", "2026-12-15": "mar15", "2026-12-16": "mer", "2026-12-17": "jeu+", "2026-12-18": "ven",
  },
  weeks: {
    lun: [
      ["07:55", "09:50", "FRANCAIS", "G41 (pc-ti)"],
      ["10:05", "12:00", "ED.PHYSIQUE & SPORT.", "GYMNASE"],
      ["13:00", "14:55", "PHYSIQUE-CHIMIE", "K102 (pc-ti)"],
    ],
    mar: [
      ["07:55", "09:50", "SCIENCES INGENIEUR", "Bât K102-LABO SII"],
      ["10:05", "12:00", "MATHEMATIQUES", "K91 (pc-ti-son)"],
      ["13:00", "13:55", "FRANCAIS", "H105 (pc-vid-son-tab noir)"],
      ["16:05", "17:00", "ESPAGNOL LV", "E21 (pc)"],
      ["17:05", "18:00", "ANGLAIS LV", "E34 (pc-vid)"],
    ],
    "mar+": [
      ["07:55", "09:50", "SCIENCES INGENIEUR", "Bât K102-LABO SII"],
      ["10:05", "12:00", "MATHEMATIQUES", "K91 (pc-ti-son)"],
      ["13:00", "13:55", "FRANCAIS", "H105 (pc-vid-son-tab noir)"],
      ["14:00", "14:55", "ACCOMP. PERSONNALISE", "K99"],
      ["16:05", "17:00", "ESPAGNOL LV", "E21 (pc)"],
      ["17:05", "18:00", "ANGLAIS LV", "E34 (pc-vid)"],
    ],
    // mardi 15 : le prof d'espagnol est absent (visible avec « Tout voir »)
    mar15: [
      ["07:55", "09:50", "SCIENCES INGENIEUR", "Bât K102-LABO SII"],
      ["10:05", "12:00", "MATHEMATIQUES", "K91 (pc-ti-son)"],
      ["13:00", "13:55", "FRANCAIS", "H105 (pc-vid-son-tab noir)"],
      ["16:05", "17:00", "ESPAGNOL LV", "E21 (pc)", "Prof. absent", true],
      ["17:05", "18:00", "ANGLAIS LV", "E34 (pc-vid)"],
    ],
    mer: [
      ["07:55", "09:50", "PHYSIQUE-CHIMIE", ""],
      ["10:05", "11:00", "HISTOIRE-GEOGRAPHIE", "H117 (pc-ti)"],
      ["11:05", "12:00", "ENS. MORAL & CIVIQUE", ""],
    ],
    "mer-": [
      ["07:55", "09:50", "PHYSIQUE-CHIMIE", ""],
      ["10:05", "11:00", "HISTOIRE-GEOGRAPHIE", "H117 (pc-ti)"],
    ],
    jeu: [
      ["07:55", "08:50", "PHYSIQUE-CHIMIE", ""],
      ["08:55", "09:50", "SCIENCES VIE & TERRE", ""],
      ["10:05", "12:00", "FRANCAIS", "G41 (pc-ti)"],
      ["14:00", "14:55", "MATHEMATIQUES", "K106 (pc-ti)"],
      ["16:05", "18:00", "HISTOIRE-GEOGRAPHIE", "G48 (pc-ti)"],
    ],
    "jeu+": [
      ["07:55", "08:50", "PHYSIQUE-CHIMIE", ""],
      ["08:55", "09:50", "SCIENCES VIE & TERRE", ""],
      ["10:05", "12:00", "FRANCAIS", "G41 (pc-ti)"],
      ["13:00", "13:55", "MATHEMATIQUES", "K99", "DEVOIR"],
      ["14:00", "14:55", "MATHEMATIQUES", "K106 (pc-ti)"],
      ["16:05", "18:00", "HISTOIRE-GEOGRAPHIE", "G48 (pc-ti)"],
    ],
    jeu10: [
      ["07:55", "08:50", "SCIENCES INGENIEUR", "Bât K102-LABO SII"],
      ["08:55", "09:50", "PHYSIQUE-CHIMIE", ""],
      ["10:05", "12:00", "FRANCAIS", "G41 (pc-ti)"],
      ["13:00", "13:55", "MATHEMATIQUES", "K99"],
      ["14:00", "14:55", "SCIENCES VIE & TERRE", ""],
      ["16:05", "18:00", "HISTOIRE-GEOGRAPHIE", "G48 (pc-ti)"],
    ],
    ven: [
      ["07:55", "09:50", "SCIENCES INGENIEUR", "Bât K102-LABO SII"],
      ["10:05", "11:00", "ANGLAIS LV", "E34 (pc-vid)"],
      ["11:05", "12:00", "ESPAGNOL LV", "E21 (pc)"],
    ],
    "ven+": [
      ["07:55", "08:50", "ESPAGNOL LV", "E21 (pc)"],
      ["08:55", "09:50", "SCIENCES INGENIEUR", "Bât K102-LABO SII"],
      ["10:05", "11:00", "ANGLAIS LV", "E34 (pc-vid)"],
      ["13:00", "14:55", "PHILOSOPHIE", "H06 (pc)"],
      ["15:05", "16:00", "ENS. MORAL & CIVIQUE", "H117 (pc-ti)"],
    ],
  },
  // Les 3 vues de « Choisis ton affichage » (réglages de la page Profil)
  views: {
    defaut: { canceled: false, labels: true, upper: true, room: false },
    tout:   { canceled: true,  labels: true, upper: true, room: false },
    epure:  { canceled: false, labels: true, upper: false, room: true },
    minuscules: { canceled: false, labels: true, upper: false, room: false },
  },
  // Notification « Alerte avant le premier cours »
  notification: { day: "mar.", date: "15", start: "10:05", subject: "MATHEMATIQUES", room: "K91 (pc-ti-son)" },
};
