#!/usr/bin/env python3
"""
Holiday & observance calendars for Clarity  ->  calendars/*.ics

Makes one calendar file per topic, so each one gets its own show/hide switch in Clarity:
  calendars/us-california.ics   US & California holidays and civic dates
  calendars/christian.ics       calendars/jewish.ics      calendars/islamic.ics
  calendars/hindu.ics           calendars/sikh.ics        calendars/buddhist.ics
  calendars/chinese.ics         calendars/persian.ics
  calendars/shopping.ics        Black Friday, Cyber Monday and other shopping dates
  calendars/marketing.ics       Galentine's Day, National Sticker Day and other marketing moments

Every date is calculated (including moon-based calendars), so nothing is downloaded
except the calculation libraries. The holidays Clarity already creates on its own are left out.
"""

import datetime as dt
import os
import re
import sys
import urllib.parse

import holidays
from convertdate import hebrew, persian
from dateutil.easter import EASTER_ORTHODOX, easter
from hijridate import Hijri
from lunardate import LunarDate

# ============================== SETTINGS ==============================
# Set a calendar to False to stop making it (or simply hide it in Clarity).
CALENDARS = {
    "us-california": True,
    "christian": True,
    "jewish": True,
    "islamic": True,
    "hindu": True,
    "sikh": True,
    "buddhist": True,
    "chinese": True,
    "persian": True,
    "shopping": True,
    "marketing": True,
}

# Leave out individual days by name, exactly as they appear in Clarity, for example:
# SKIP = ["National Hot Dog Day", "Boxing Day"]
SKIP = []

# Symbol shown before each day's name. Use "" for none.
PREFIX = {
    "us-california": "", "christian": "\u271d ", "jewish": "\u2721 ", "islamic": "\u262a ",
    "hindu": "\U0001f549 ", "sikh": "\u262c ", "buddhist": "\u2638 ", "chinese": "\U0001f3ee ",
    "persian": "\U0001f331 ", "shopping": "\U0001f6cd ", "marketing": "\U0001f4e3 ",
}

YEARS_BACK = 1    # include last year
YEARS_AHEAD = 3   # and the next three years
# ======================================================================

TITLES = {
    "us-california": "US & California Holidays", "christian": "Christian Observances",
    "jewish": "Jewish Holidays", "islamic": "Islamic Observances", "hindu": "Hindu Festivals",
    "sikh": "Sikh Observances", "buddhist": "Buddhist Observances", "chinese": "Chinese Festivals",
    "persian": "Persian Celebrations", "shopping": "Shopping & Commercial Dates",
    "marketing": "Marketing Moments",
}

# Clarity generates these itself; never repeat them here.
CLARITY_BUILT_IN = {
    "New Year's Day", "Martin Luther King Jr. Day", "Presidents' Day", "Memorial Day",
    "Independence Day", "Labor Day", "Columbus Day", "Veterans Day", "Thanksgiving",
    "Christmas", "Christmas Day", "Valentine's Day", "St. Patrick's Day", "Cinco de Mayo",
    "Mother's Day", "Father's Day", "Halloween", "Easter", "Easter Sunday",
}

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "calendars")
D = dt.date
DAY = dt.timedelta(days=1)


# --------------------------------------------------------------- notes
# Short notes for each day: why it matters and how it's marked. Edit the text to change a note.

ABOUT = {
    # ---------------- US & California
    "Cesar Chavez Day": "Honors labor leader Cesar Chavez, co-founder of the United Farm Workers, on his birthday. "
                        "Marked in California with service projects, marches and lessons on farmworkers' rights.",
    "Tax Day": "Deadline to file federal income tax returns, pay tax owed, or request an extension. "
               "California's state return is usually due the same day.",
    "Daylight Saving Time begins": "Clocks move forward an hour, giving later sunsets through summer. "
                                   "Many people use it as a reminder to test smoke-alarm batteries.",
    "Daylight Saving Time ends": "Clocks fall back an hour to standard time: lighter mornings, darker evenings.",
    "Flag Day": "Marks the adoption of the Stars and Stripes on June 14, 1777. Many people fly the flag; "
                "it is also the U.S. Army's birthday.",
    "Juneteenth": "Commemorates June 19, 1865, when Union troops brought word of emancipation to enslaved people "
                  "in Galveston, Texas. Celebrated with cookouts, parades, music and reflection; a federal holiday since 2021.",
    "Patriot Day": "Remembers the nearly 3,000 people killed in the September 11, 2001 attacks. Observed with moments "
                   "of silence, memorial services and volunteering as a National Day of Service.",
    "Native American Day": "California's day honoring Native American cultures and contributions. "
                           "Marked with powwows, cultural events and education.",
    "Pearl Harbor Remembrance Day": "Remembers the more than 2,400 Americans killed in the December 7, 1941 attack "
                                    "that brought the U.S. into World War II. Flags fly at half-staff.",

    # ---------------- Christian
    "Epiphany": "Celebrates the Magi's visit to the infant Jesus (and, in Eastern churches, his baptism), ending the "
                "12 days of Christmas. Traditions include king cake and blessing homes.",
    "Orthodox Christmas": "Christmas for churches that follow the Julian calendar, such as the Russian, Serbian, Coptic "
                          "and Ethiopian churches. Often preceded by a fast and marked with a night liturgy and a festive meal.",
    "Mardi Gras (Shrove Tuesday)": "Last day before the Lenten fast. Celebrated with feasting, parades and carnival "
                                   "(New Orleans, Rio) or with pancakes in the British tradition.",
    "Ash Wednesday": "Start of Lent, about 40 days of prayer, fasting and repentance before Easter. Many Christians "
                     "receive a cross of ashes on the forehead.",
    "Palm Sunday": "Recalls Jesus' entry into Jerusalem as crowds waved palm branches, and begins Holy Week. "
                   "Churches hand out palms.",
    "Maundy Thursday": "Commemorates the Last Supper, when Jesus washed his disciples' feet and shared bread and wine. "
                       "Many churches hold evening services with foot washing.",
    "Good Friday": "Marks the crucifixion and death of Jesus. A solemn day of fasting and services, often around 3 p.m.",
    "Ascension Day": "Marks Jesus' ascension into heaven, 40 days after Easter. Observed with church services, "
                     "especially in Catholic and European traditions.",
    "Pentecost": "Celebrates the Holy Spirit coming to the apostles 50 days after Easter, often called the Church's "
                 "birthday. Churches often decorate in red.",
    "All Saints' Day": "Honors all saints, known and unknown. Many Catholics attend Mass; in Latin America it "
                       "overlaps with Día de los Muertos.",
    "First Sunday of Advent": "Start of Advent, four weeks of preparing for Christmas, and of the church year. "
                              "Families light the first candle of an Advent wreath.",
    "Christmas Eve": "Night before Christmas. Many attend candlelight or midnight services, share a family dinner, "
                     "or open one gift early.",
    "Orthodox Easter": "Easter (Pascha) for Orthodox churches, dated by the Julian calendar. Marked with a midnight "
                       "candlelight service, red-dyed eggs and the end of the Lenten fast.",

    # ---------------- Jewish
    "Rosh Hashanah": "Jewish New Year and start of the High Holy Days, a time of reflection. The shofar (ram's horn) "
                     "is blown, and apples dipped in honey wish for a sweet year.",
    "Yom Kippur": "Day of Atonement, the holiest day of the Jewish year. Observed with a 25-hour fast and prayers "
                  "for forgiveness, ending with a break-fast meal.",
    "Sukkot": "Harvest festival recalling the Israelites' years in the desert. Families build and eat in a sukkah "
              "(temporary hut) and wave the lulav and etrog.",
    "Shemini Atzeret": "Festival right after Sukkot, when the prayer for rain in Israel's coming season is added.",
    "Simchat Torah": "Celebrates finishing and restarting the yearly cycle of Torah readings, with singing and "
                     "dancing with the Torah scrolls.",
    "Hanukkah": "Festival of Lights recalling the rededication of the Temple in Jerusalem and the oil that lasted "
                "eight nights. Families light the menorah, play dreidel and eat latkes and jelly doughnuts.",
    "Tu BiShvat": "New Year of the Trees. Marked by eating fruits, especially those of Israel, and planting trees; "
                  "some hold a Tu BiShvat seder.",
    "Purim": "Celebrates Queen Esther saving the Jews of ancient Persia. People hear the Book of Esther read, wear "
             "costumes, give food gifts and charity, and share a festive meal.",
    "Passover": "Commemorates the Exodus from slavery in Egypt. Begins with the Seder meal retelling the story; "
                "for the week, leavened bread is avoided and matzah is eaten.",
    "Shavuot": "Marks the giving of the Torah at Mount Sinai and the wheat harvest. Customs include all-night Torah "
               "study and dairy foods like cheesecake and blintzes.",
    "Tisha B'Av": "Day of mourning for the destruction of both Temples in Jerusalem and other tragedies. Observed "
                  "with a 25-hour fast and the reading of Lamentations.",

    # ---------------- Islamic
    "Islamic New Year": "Start of the Hijri year, counted from the Prophet Muhammad's migration from Mecca to Medina "
                        "in 622 CE. Usually a quiet day of reflection.",
    "Ashura": "10th of Muharram. Many Sunni Muslims fast, recalling Moses' deliverance; Shia Muslims mourn the "
              "martyrdom of Imam Husayn at Karbala with gatherings and processions.",
    "Mawlid an-Nabi": "Celebrates the Prophet Muhammad's birth with gatherings, poetry, sermons and shared food "
                      "(many Shia mark it on the 17th; some Muslims don't observe it).",
    "Isra and Mi'raj": "Recalls the Prophet Muhammad's night journey to Jerusalem and ascent to heaven, when the five "
                       "daily prayers were given. Observed with prayer and retelling the story.",
    "Shab-e-Barat": "Night of Forgiveness in mid-Sha'ban, observed especially in South Asia with night prayers, "
                    "visits to graves and charity.",
    "Ramadan begins": "First day of Ramadan, the month of fasting from dawn to sunset, prayer, Quran reading and "
                      "charity. Each fast is broken at sunset with an iftar meal.",
    "Laylat al-Qadr": "Night of Power, when the first verses of the Quran were revealed, described as better than a "
                      "thousand months. Muslims spend it in prayer.",
    "Eid al-Fitr": "Festival ending Ramadan. Starts with a morning prayer; families give charity (zakat al-fitr), "
                   "wear new clothes, visit and feast.",
    "Day of Arafah": "Most important day of the Hajj, when pilgrims gather on the plain of Arafat to pray. "
                     "Muslims not on Hajj often fast.",
    "Eid al-Adha": "Festival of Sacrifice honoring Abraham's willingness to sacrifice his son. Marked with prayer "
                   "and an animal sacrifice (qurbani) whose meat is shared with family and people in need.",

    # ---------------- Hindu
    "Makar Sankranti": "Harvest festival marking the sun's move into Capricorn and longer days. Celebrated with kite "
                       "flying, holy river dips and sesame-and-jaggery sweets.",
    "Pongal": "Tamil harvest festival thanking the sun. Families boil new rice with milk and jaggery until it "
              "overflows, a sign of abundance.",
    "Vasant Panchami": "Welcomes spring and honors Saraswati, goddess of knowledge and the arts. People wear yellow, "
                       "honor books and instruments, and children often begin learning to write.",
    "Maha Shivaratri": "Great Night of Shiva. Devotees fast, keep an all-night vigil, chant and offer milk and "
                       "bilva leaves to the Shiva lingam.",
    "Holika Dahan": "Bonfire night before Holi, recalling the burning of the demoness Holika and the triumph of "
                    "good over evil.",
    "Holi": "Festival of colors celebrating spring and good over evil. People throw colored powder and water, "
            "sing, dance and share sweets like gujiya.",
    "Ugadi / Gudi Padwa": "New Year in the Telugu, Kannada and Marathi calendars. Homes are decorated, a gudi flag "
                          "is raised in Maharashtra, and a dish of sweet, sour and bitter flavors is shared.",
    "Ram Navami": "Birth of Lord Rama. Devotees fast, read the Ramayana, sing bhajans and hold processions.",
    "Vishu": "Kerala's New Year. The day starts by viewing the Vishukkani, an arrangement of fruit, gold and "
             "flowers for prosperity; elders give money to children.",
    "Puthandu (Tamil New Year)": "First day of the Tamil month of Chithirai. Homes are decorated with kolam "
                                 "designs, and families share a feast including mango pachadi.",
    "Rath Yatra": "Chariot festival of Lord Jagannath, famous in Puri, Odisha. Devotees pull huge wooden chariots "
                  "carrying the deities through the streets.",
    "Raksha Bandhan": "Celebrates the bond between siblings. Sisters tie a rakhi thread on their brothers' wrists, "
                      "and brothers give gifts and promise protection.",
    "Krishna Janmashtami": "Birth of Lord Krishna. Devotees fast until midnight, his hour of birth, and sing "
                           "devotional songs; in Maharashtra, human pyramids break a pot of curd (Dahi Handi).",
    "Ganesh Chaturthi": "Birth of Lord Ganesha, remover of obstacles. Clay idols are worshipped at home and in "
                        "public for up to 10 days, then immersed in water; modak sweets are offered.",
    "Onam": "Kerala's harvest festival welcoming the legendary King Mahabali. Celebrated with flower carpets "
            "(pookalam), a vegetarian feast on banana leaves (sadya) and snake-boat races.",
    "Durga Ashtami": "Eighth day of Navratri, honoring Goddess Durga. Many worship young girls as forms of the "
                     "goddess (Kanya Puja); a high point of Durga Puja in Bengal.",
    "Dussehra (Vijayadashami)": "Victory of good over evil: Rama's defeat of Ravana and Durga's victory over "
                                "Mahishasura. Effigies of Ravana are burned, and Durga idols are immersed.",
    "Karwa Chauth": "Married women, mainly in North India, fast from sunrise until moonrise for their husbands' "
                    "well-being, breaking the fast after seeing the moon.",
    "Naraka Chaturdashi (Choti Diwali)": "Day before Diwali, recalling Krishna's defeat of the demon Narakasura. "
                                         "Marked with early oil baths, lamps and firecrackers.",
    "Diwali": "Festival of Lights, celebrating light over darkness and Rama's return to Ayodhya, with worship of "
              "Lakshmi, goddess of wealth. Homes glow with lamps, rangoli and fireworks; families share sweets and gifts.",
    "Govardhan Puja": "Day after Diwali, recalling Krishna lifting Govardhan Hill to shelter villagers. Devotees "
                      "offer a 'mountain' of food (Annakut) to Krishna.",
    "Bhai Dooj": "Siblings' day after Diwali. Sisters put a tilak on their brothers' foreheads and pray for their "
                 "long life; brothers give gifts.",
    "Chhath Puja": "Festival of the sun god, popular in Bihar and eastern India. Devotees fast, stand in rivers "
                   "and offer prayers to the setting and rising sun.",

    # ---------------- Sikh
    "Guru Gobind Singh Jayanti (Prakash Purab)": "Birth anniversary of Guru Gobind Singh, the tenth Sikh Guru, who "
                                                 "founded the Khalsa. Gurdwaras hold scripture readings, kirtan, processions and langar.",
    "Guru Ravidas Jayanti": "Birth anniversary of the poet-saint Guru Ravidas, who taught equality; his hymns are in "
                            "the Guru Granth Sahib. Marked with kirtan, processions and langar.",
    "Vaisakhi": "Spring harvest festival and the day in 1699 Guru Gobind Singh founded the Khalsa. Celebrated with "
                "gurdwara services, Nagar Kirtan processions, bhangra and langar.",
    "Guru Nanak Jayanti (Gurpurab)": "Birth anniversary of Guru Nanak, founder of Sikhism. Gurdwaras hold a 48-hour "
                                     "reading of the Guru Granth Sahib, dawn processions, kirtan and langar.",
    "Guru Tegh Bahadur Shaheedi Divas": "Remembers the martyrdom of Guru Tegh Bahadur, the ninth Guru, executed in "
                                        "Delhi in 1675 for defending religious freedom. Observed with prayers and kirtan.",
    "Bandi Chhor Divas": "Celebrates Guru Hargobind's release from Gwalior Fort along with 52 imprisoned princes. "
                         "Sikhs light lamps and fireworks, especially at the Golden Temple.",
    "Hola Mohalla": "Festival begun by Guru Gobind Singh, held at Anandpur Sahib after Holi. Features martial arts "
                    "(gatka), poetry, processions and langar.",

    # ---------------- Buddhist
    "Magha Puja (Sangha Day)": "Recalls 1,250 enlightened monks gathering, unplanned, to hear the Buddha teach. "
                               "Buddhists visit temples, make merit and walk candlelit processions.",
    "Vesak (Buddha Day)": "Holiest Buddhist day, marking the Buddha's birth, enlightenment and passing. Observed "
                          "with temple visits, lanterns, meditation and acts of generosity.",
    "Asalha Puja (Dharma Day)": "Marks the Buddha's first sermon. The next day monks begin the three-month rains "
                                "retreat (Vassa).",
    "Buddha's Birthday (East Asian)": "Celebrates the Buddha's birth in China, Korea, Taiwan and beyond. Temples "
                                      "hang lanterns, and people pour water over statues of the infant Buddha.",
    "Bodhi Day": "Marks the Buddha's enlightenment under the Bodhi tree, observed by many Mahayana Buddhists "
                 "(Rohatsu in Japan) with meditation and chanting.",

    # ---------------- Chinese
    "Chinese New Year's Eve": "Families gather for the year's most important meal, the reunion dinner; red "
                              "envelopes are given and many stay up to welcome the new year.",
    "Lunar New Year": "Biggest festival in Chinese and many Asian cultures. Celebrated with family visits, red "
                      "envelopes of money, lion and dragon dances, firecrackers and lucky foods like dumplings.",
    "Lantern Festival": "15th day of the new year, closing the New Year season. People admire lanterns, solve "
                        "lantern riddles and eat sweet rice balls (tangyuan).",
    "Qingming Festival (Tomb-Sweeping Day)": "Families clean ancestors' graves, offer food and incense, and enjoy "
                                             "spring outings.",
    "Dragon Boat Festival": "Honors the poet Qu Yuan. Known for dragon-boat races and zongzi, sticky rice wrapped "
                            "in bamboo leaves.",
    "Qixi Festival": "Chinese Valentine's Day, from the legend of a cowherd and a weaver girl who meet once a year "
                     "on a bridge of magpies.",
    "Ghost Festival": "Peak of the Ghost Month, when spirits are believed to visit. People offer food, burn incense "
                      "and paper offerings, and float lanterns on water.",
    "Mid-Autumn Festival": "Harvest festival under the year's brightest full moon. Families gather to admire the "
                           "moon, carry lanterns and share mooncakes.",
    "Double Ninth Festival": "Day for honoring elders and warding off bad luck. People climb hills, drink "
                             "chrysanthemum wine and eat chongyang cake.",

    # ---------------- Persian
    "Chaharshanbe Suri": "Fire festival on the eve of the year's last Wednesday. People jump over bonfires to "
                         "leave the past year's troubles behind.",
    "Nowruz (Persian New Year)": "New Year at the spring equinox, celebrated for over 3,000 years by Iranians, Kurds, "
                                 "Afghans, Central Asians and others. Families set a haft-sin table of seven symbolic "
                                 "items, visit relatives and give gifts.",
    "Sizdah Bedar": "13th day of the new year, ending Nowruz. Families picnic outdoors and toss their sprouted "
                    "greens (sabzeh) into running water to cast away bad luck.",
    "Shab-e Yalda": "Winter-solstice night celebrating the return of the light. Families stay up late with "
                    "pomegranates, watermelon, nuts and poetry by Hafez.",

    # ---------------- Shopping & commercial
    "National Doctors' Day": "Thanks physicians; the date marks Dr. Crawford Long's first use of ether anesthesia in "
                             "1842. The red carnation is its symbol.",
    "Administrative Professionals Day": "Recognizes administrative and office staff. Common gestures: cards, "
                                        "flowers, a team lunch or gift cards.",
    "Teacher Appreciation Day": "Falls during Teacher Appreciation Week in May. Students and families thank "
                                "teachers with notes, small gifts or treats.",
    "National Nurses Day": "Opens National Nurses Week (May 6-12), which ends on Florence Nightingale's birthday.",
    "Back-to-school shopping season": "One of retail's biggest seasons, for clothing, school supplies and "
                                      "electronics.",
    "Grandparents Day": "Honors grandparents on the first Sunday after Labor Day. Its official flower is the "
                        "forget-me-not.",
    "Boss's Day": "Employees show appreciation for their managers, usually with a card or treats.",
    "Singles' Day": "Began in China as a day for single people (11/11 looks like four ones) and grew into the "
                    "world's biggest online shopping day.",
    "Black Friday": "Day after Thanksgiving and the traditional start of holiday shopping, known for deep discounts "
                    "and early store openings.",
    "Small Business Saturday": "Encourages shopping at local, independent businesses; started by American Express "
                               "in 2010.",
    "Cyber Monday": "Online counterpart to Black Friday, named in 2005; one of the year's biggest online sales days.",
    "Giving Tuesday": "Global day of giving to charities after the Thanksgiving shopping days, started in 2012. "
                      "Many donations are matched.",
    "Green Monday": "One of December's biggest online shopping days, a name coined by eBay.",
    "Super Saturday": "Last Saturday before Christmas and one of the busiest in-store shopping days of the year.",
    "Boxing Day": "Holiday in the UK, Canada, Australia and elsewhere, once for giving gifts to workers; now a big "
                  "sales day, and a busy day for returns in the U.S.",
    "New Year's Eve": "Last day of the year, celebrated with parties, countdowns, fireworks and the Times Square "
                      "ball drop.",

    # ---------------- Marketing moments
    "National Sticker Day": "Celebrates stickers on the birthday of R. Stanton Avery, inventor of the self-adhesive "
                            "label.",
    "Groundhog Day": "Folk tradition in Punxsutawney, Pennsylvania: if the groundhog Phil sees his shadow, six more "
                     "weeks of winter are predicted.",
    "National Pizza Day": "A day for pizza; many pizzerias run deals.",
    "Galentine's Day": "Celebrates female friendship the day before Valentine's Day, popularized by the TV show "
                       "Parks and Recreation in 2010.",
    "National Margarita Day": "Celebrates the margarita; bars and restaurants run specials.",
    "International Women's Day": "Global day celebrating women's achievements and pushing for gender equality, "
                                 "marked by the United Nations since 1975.",
    "Pi Day": "Celebrates the number pi (3.14) on March 14, also Albert Einstein's birthday. Schools and bakeries "
              "mark it with pie.",
    "National Puppy Day": "Celebrates puppies and encourages adopting from shelters; founded in 2006.",
    "April Fools' Day": "Day of pranks and hoaxes; many brands announce joke products.",
    "National Siblings Day": "Honors brothers and sisters; started by Claudia Evart in memory of her late siblings.",
    "Earth Day": "Started in 1970 and now observed in more than 190 countries to support environmental protection, "
                 "with cleanups, tree planting and sustainability campaigns.",
    "Star Wars Day": "Named for the pun \"May the Fourth be with you.\" Fans celebrate with movie marathons, "
                     "costumes and themed sales.",
    "National Burger Day": "A day for hamburgers; many restaurants offer deals.",
    "National Donut Day": "Started by the Salvation Army in 1938 to honor volunteers who served donuts to soldiers "
                          "in World War I. Many shops give away free donuts.",
    "National Best Friends Day": "A day to celebrate and thank your closest friends.",
    "National Selfie Day": "A social-media day celebrating the selfie.",
    "World Emoji Day": "Held on July 17, the date shown on the calendar emoji; new emoji are often announced "
                       "around it.",
    "National Hot Dog Day": "Celebrates the hot dog during National Hot Dog Month; many restaurants run deals.",
    "National Ice Cream Day": "Created by President Reagan in 1984, on the third Sunday of July during National "
                              "Ice Cream Month.",
    "International Self-Care Day": "Held on 7/24 as a reminder that self-care matters 24 hours a day, 7 days a week.",
    "National Avocado Day": "A day for avocados and guacamole; many restaurants run deals.",
    "Friendship Day": "Celebrates friendship on the first Sunday of August in the U.S. and India; the UN's "
                      "International Day of Friendship is July 30.",
    "National Dog Day": "Founded in 2004 to celebrate dogs and encourage shelter adoption.",
    "Talk Like a Pirate Day": "Tongue-in-cheek day for talking like a pirate, started in 1995 and popularized by "
                              "humorist Dave Barry.",
    "National Coffee Day": "Many coffee shops offer free or discounted coffee.",
    "National Taco Day": "A day for tacos; many restaurants run specials.",
    "National Cat Day": "Founded in 2005 to celebrate cats and encourage shelter adoption.",
    "Día de los Muertos": "Mexican tradition honoring loved ones who have died. Families build ofrendas (altars) "
                          "with photos, marigolds, candles, sugar skulls and favorite foods, and visit graves.",
    "World Kindness Day": "Encourages acts of kindness worldwide; started in 1998 by the World Kindness Movement.",
    "National Cookie Day": "A day for cookies; many bakeries run deals.",
    "Leap Day": "Extra day added about every four years to keep the calendar in step with the Earth's orbit. "
                "People born today are called leaplings.",
}

# What to search for on Wikipedia when it differs from the day's name.
WIKI = {
    "Tax Day": "Tax Day (United States)",
    "Daylight Saving Time begins": "Daylight saving time in the United States",
    "Daylight Saving Time ends": "Daylight saving time in the United States",
    "Native American Day": "Native American Day",
    "Mardi Gras (Shrove Tuesday)": "Mardi Gras",
    "Ugadi / Gudi Padwa": "Ugadi",
    "Dussehra (Vijayadashami)": "Vijayadashami",
    "Guru Nanak Jayanti (Gurpurab)": "Guru Nanak Gurpurab",
    "Guru Tegh Bahadur Shaheedi Divas": "Guru Tegh Bahadur",
    "Lunar New Year": "Chinese New Year",
    "Back-to-school shopping season": "Back-to-school",
    "Star Wars Day": "Star Wars Day",
}


# --------------------------------------------------------------- date helpers

def nth_weekday(year, month, weekday, n):
    """n-th weekday (Mon=0) of a month; n=-1 for the last one."""
    if n > 0:
        first = D(year, month, 1)
        return first + dt.timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))
    last = D(year + (month == 12), month % 12 + 1, 1) - DAY
    return last - dt.timedelta(days=(last.weekday() - weekday) % 7)


def thanksgiving(year):
    return nth_weekday(year, 11, 3, 4)


def ev(start, name, note="", days=1):
    return {"start": start, "days": days, "name": name, "note": note}


# --------------------------------------------------------------- US & California

def tax_day(year):
    """Federal tax filing deadline: April 15, moved past weekends and DC Emancipation Day."""
    eman = D(year, 4, 16)
    if eman.weekday() == 5:
        eman -= DAY
    elif eman.weekday() == 6:
        eman += DAY
    d = D(year, 4, 15)
    while d.weekday() >= 5 or d == eman:
        d += DAY
    return d


def us_california(year):
    return [
        ev(D(year, 3, 31), "Cesar Chavez Day", "California state holiday."),
        ev(tax_day(year), "Tax Day", "Federal income tax filing deadline."),
        ev(nth_weekday(year, 3, 6, 2), "Daylight Saving Time begins", "Clocks go forward one hour at 2 AM."),
        ev(D(year, 6, 14), "Flag Day"),
        ev(D(year, 6, 19), "Juneteenth", "Federal holiday."),
        ev(D(year, 9, 11), "Patriot Day"),
        ev(nth_weekday(year, 9, 4, 4), "Native American Day", "California observance."),
        ev(nth_weekday(year, 11, 6, 1), "Daylight Saving Time ends", "Clocks go back one hour at 2 AM."),
        ev(D(year, 12, 7), "Pearl Harbor Remembrance Day"),
    ]


# --------------------------------------------------------------- religious & cultural

def christian(year):
    e, o = easter(year), easter(year, EASTER_ORTHODOX)
    advent = D(year, 12, 25) - dt.timedelta(days=D(year, 12, 25).weekday() + 1 + 21)
    out = [
        ev(D(year, 1, 6), "Epiphany"),
        ev(D(year, 1, 7), "Orthodox Christmas"),
        ev(e - dt.timedelta(days=47), "Mardi Gras (Shrove Tuesday)"),
        ev(e - dt.timedelta(days=46), "Ash Wednesday", "Lent begins."),
        ev(e - dt.timedelta(days=7), "Palm Sunday"),
        ev(e - dt.timedelta(days=3), "Maundy Thursday"),
        ev(e - dt.timedelta(days=2), "Good Friday"),
        ev(e + dt.timedelta(days=39), "Ascension Day"),
        ev(e + dt.timedelta(days=49), "Pentecost"),
        ev(D(year, 11, 1), "All Saints' Day"),
        ev(advent, "First Sunday of Advent"),
        ev(D(year, 12, 24), "Christmas Eve"),
    ]
    if o != e:  # when both Easters fall on the same day, Clarity's Easter already covers it
        out.append(ev(o, "Orthodox Easter"))
    return out


JEWISH_NOTE = "Begins at sundown the evening before."


def jewish(year):
    out = []
    for hy in (year + 3760, year + 3761):
        adar = 13 if hebrew.leap(hy) else 12

        def g(month, day):
            return D(*hebrew.to_gregorian(hy, month, day))
        tisha = g(5, 9)
        if tisha.weekday() == 5:  # postponed when it falls on Shabbat
            tisha += DAY
        out += [
            ev(g(7, 1), "Rosh Hashanah", JEWISH_NOTE, days=2),
            ev(g(7, 10), "Yom Kippur", JEWISH_NOTE),
            ev(g(7, 15), "Sukkot", JEWISH_NOTE, days=7),
            ev(g(7, 22), "Shemini Atzeret", JEWISH_NOTE),
            ev(g(7, 23), "Simchat Torah", JEWISH_NOTE),
            ev(g(9, 25), "Hanukkah", "First candle is lit the evening before.", days=8),
            ev(g(11, 15), "Tu BiShvat", JEWISH_NOTE),
            ev(g(adar, 14), "Purim", JEWISH_NOTE),
            ev(g(1, 15), "Passover", JEWISH_NOTE + " The first Seder is that evening.", days=8),
            ev(g(3, 6), "Shavuot", JEWISH_NOTE, days=2),
            ev(tisha, "Tisha B'Av", JEWISH_NOTE),
        ]
    return out


ISLAMIC_NOTE = ("Begins at sundown the evening before. Based on the Umm al-Qura calendar; "
                "local moon sighting can move it by a day.")


def islamic(year):
    out = []
    first = int((year - 622) * 1.0307)
    for hy in range(first - 1, first + 3):
        def g(month, day):
            try:
                return Hijri(hy, month, day).to_gregorian()
            except (ValueError, OverflowError):
                return None
        for month, day, name in [
            (1, 1, "Islamic New Year"), (1, 10, "Ashura"), (3, 12, "Mawlid an-Nabi"),
            (7, 27, "Isra and Mi'raj"), (8, 15, "Shab-e-Barat"), (9, 1, "Ramadan begins"),
            (9, 27, "Laylat al-Qadr"), (10, 1, "Eid al-Fitr"), (12, 9, "Day of Arafah"),
            (12, 10, "Eid al-Adha"),
        ]:
            d = g(month, day)
            if d:
                note = ISLAMIC_NOTE
                if name == "Laylat al-Qadr":
                    note = "Commonly observed on the 27th night of Ramadan. " + ISLAMIC_NOTE
                out.append(ev(D(d.year, d.month, d.day), name, note))
    return out


INDIA_NOTE = "Date from India's official holiday list; some communities observe it a day earlier or later."
HINDU = {
    "Makar Sankranti": "Makar Sankranti", "Pongal": "Pongal",
    "Basant Panchami / Shri Panchami": "Vasant Panchami", "Maha Shivaratri": "Maha Shivaratri",
    "Holika Dahan": "Holika Dahan", "Holi": "Holi", "Ugadi": "Ugadi / Gudi Padwa",
    "Gudi Padwa": "Ugadi / Gudi Padwa", "Ram Navami": "Ram Navami", "Vishu": "Vishu",
    "Meshadi (Tamil New Year's Day)": "Puthandu (Tamil New Year)", "Rath Yatra": "Rath Yatra",
    "Raksha Bandhan": "Raksha Bandhan", "Janmashtami (Vaishnava)": "Krishna Janmashtami",
    "Janmashtami (Smarta)": "Krishna Janmashtami", "Ganesh Chaturthi / Vinayak Chaturthi": "Ganesh Chaturthi",
    "Onam": "Onam", "Dussehra (Mahashtami)": "Durga Ashtami", "Dussehra": "Dussehra (Vijayadashami)",
    "Karaka Chaturthi (Karwa Chouth)": "Karwa Chauth", "Naraka Chaturdashi": "Naraka Chaturdashi (Choti Diwali)",
    "Diwali": "Diwali", "Govardhan Puja": "Govardhan Puja", "Bhai Duj": "Bhai Dooj",
    "Pratihar Shashthi or Surya Shashthi (Chhath Puja)": "Chhath Puja",
}
SIKH = {
    "Guru Gobind Singh's Birthday": "Guru Gobind Singh Jayanti (Prakash Purab)",
    "Guru Ravi Das's Birthday": "Guru Ravidas Jayanti", "Vaisakhi": "Vaisakhi",
    "Guru Nanak's Birthday": "Guru Nanak Jayanti (Gurpurab)",
    "Guru Tegh Bahadur's Martyrdom Day": "Guru Tegh Bahadur Shaheedi Divas",
}
_india_cache = {}


def india(year):
    """{library name: [dates]} from India's official public + optional holiday lists."""
    if year not in _india_cache:
        found = {}
        try:
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                h = holidays.country_holidays("IN", years=year, categories=("public", "optional"),
                                              language="en_US")
            for d, names in h.items():
                for n in names.split("; "):
                    found.setdefault(n.strip(), []).append(d)
        except Exception as e:  # years beyond the library's tables
            print("  India holiday list not available for %d (%s)" % (year, e))
        _india_cache[year] = found
    return _india_cache[year]


def hindu(year):
    out, seen = [], set()
    data = india(year)
    for lib_name, name in HINDU.items():
        if lib_name.startswith("Janmashtami"):
            continue
        for d in data.get(lib_name, []):
            if (name, d) not in seen:
                seen.add((name, d))
                out.append(ev(d, name, INDIA_NOTE))
    # Krishna Janmashtami: the two traditions sometimes differ by a day; show one entry.
    smarta = data.get("Janmashtami (Smarta)", [])
    vaishnava = data.get("Janmashtami (Vaishnava)", [])
    for d in smarta or vaishnava:
        note = INDIA_NOTE
        other = [v for v in vaishnava if v != d]
        if smarta and other:
            note = "Vaishnava communities (such as ISKCON) observe it on %s. " % other[0].strftime("%B %d") + INDIA_NOTE
        out.append(ev(d, "Krishna Janmashtami", note))
    return out


def sikh(year):
    out = []
    data = india(year)
    for lib_name, name in SIKH.items():
        for d in data.get(lib_name, []):
            out.append(ev(d, name, INDIA_NOTE + " The Nanakshahi calendar used by some gurdwaras can differ."))
    for d in data.get("Diwali", []):
        out.append(ev(d, "Bandi Chhor Divas", "Observed on Diwali."))
    for d in data.get("Holi", []):
        out.append(ev(d + DAY, "Hola Mohalla", "Begins the day after Holi."))
    return out


def buddhist(year):
    out = []
    try:
        th = holidays.country_holidays("TH", years=year, language="en_US")
    except Exception:
        th = {}
    names = {"Makha Bucha": "Magha Puja (Sangha Day)", "Visakha Bucha": "Vesak (Buddha Day)",
             "Asarnha Bucha": "Asalha Puja (Dharma Day)"}
    for d, n in th.items():
        for part in n.split("; "):
            if part in names:
                out.append(ev(d, names[part], "Theravada date (Thailand's calendar); other countries can differ."))
    bday = LunarDate(year, 4, 8).to_solar_date()
    out.append(ev(bday, "Buddha's Birthday (East Asian)", "8th day of the 4th lunar month."))
    out.append(ev(D(year, 12, 8), "Bodhi Day"))
    return out


ZODIAC = ["Rat", "Ox", "Tiger", "Rabbit", "Dragon", "Snake", "Horse", "Goat", "Monkey", "Rooster", "Dog", "Pig"]


def chinese(year):
    def lunar(m, d):
        return LunarDate(year, m, d).to_solar_date()
    new_year = lunar(1, 1)
    out = [
        ev(new_year - DAY, "Chinese New Year's Eve"),
        ev(new_year, "Lunar New Year (Year of the %s)" % ZODIAC[(year - 4) % 12]),
        ev(lunar(1, 15), "Lantern Festival"),
        ev(lunar(5, 5), "Dragon Boat Festival"),
        ev(lunar(7, 7), "Qixi Festival"),
        ev(lunar(7, 15), "Ghost Festival"),
        ev(lunar(8, 15), "Mid-Autumn Festival"),
        ev(lunar(9, 9), "Double Ninth Festival"),
    ]
    try:
        cn = holidays.country_holidays("CN", years=year, language="en_US")
        qingming = [d for d, n in cn.items() if n == "Tomb-Sweeping Day"]
    except Exception:
        qingming = []
    if qingming:
        out.append(ev(qingming[0], "Qingming Festival (Tomb-Sweeping Day)"))
    return out


def nowruz(year):
    try:
        ir = holidays.country_holidays("IR", years=year, language="en_US")
        for d, n in sorted(ir.items()):
            if "Nowruz" in [p.strip() for p in n.split(";")]:
                return d
    except Exception:
        pass
    return D(*persian.to_gregorian(year - 621, 1, 1))


def persian_days(year):
    nr = nowruz(year)
    last_wed = nr - DAY
    while last_wed.weekday() != 2:
        last_wed -= DAY
    return [
        ev(last_wed - DAY, "Chaharshanbe Suri", "Celebrated this evening, the eve of the last Wednesday before Nowruz."),
        ev(nr, "Nowruz (Persian New Year)"),
        ev(nr + dt.timedelta(days=12), "Sizdah Bedar", "13th day of the new year, spent outdoors."),
        ev(D(*persian.to_gregorian(year - 621, 9, 30)), "Shab-e Yalda", "Celebrated this evening, the longest night of the year."),
    ]


# --------------------------------------------------------------- commercial & marketing

def shopping(year):
    tg = thanksgiving(year)
    christmas = D(year, 12, 25)
    april_last_sat = nth_weekday(year, 4, 5, -1)
    may_first_sun = nth_weekday(year, 5, 6, 1)
    return [
        ev(D(year, 3, 30), "National Doctors' Day"),
        ev(april_last_sat - dt.timedelta(days=3), "Administrative Professionals Day"),
        ev(may_first_sun + dt.timedelta(days=2), "Teacher Appreciation Day", "During Teacher Appreciation Week."),
        ev(D(year, 5, 6), "National Nurses Day"),
        ev(D(year, 8, 1), "Back-to-school shopping season", "Most schools start in mid to late August."),
        ev(nth_weekday(year, 9, 0, 1) + dt.timedelta(days=6), "Grandparents Day"),
        ev(D(year, 10, 16), "Boss's Day"),
        ev(D(year, 11, 11), "Singles' Day"),
        ev(tg + DAY, "Black Friday"),
        ev(tg + 2 * DAY, "Small Business Saturday"),
        ev(tg + 4 * DAY, "Cyber Monday"),
        ev(tg + 5 * DAY, "Giving Tuesday"),
        ev(nth_weekday(year, 12, 0, 2), "Green Monday"),
        ev(christmas - dt.timedelta(days=(christmas.weekday() - 5) % 7 or 7), "Super Saturday",
           "Last Saturday before Christmas."),
        ev(D(year, 12, 26), "Boxing Day"),
        ev(D(year, 12, 31), "New Year's Eve"),
    ]


def marketing(year):
    out = [
        ev(D(year, 1, 13), "National Sticker Day"),
        ev(D(year, 2, 2), "Groundhog Day"),
        ev(D(year, 2, 9), "National Pizza Day"),
        ev(D(year, 2, 13), "Galentine's Day"),
        ev(D(year, 2, 22), "National Margarita Day"),
        ev(D(year, 3, 8), "International Women's Day"),
        ev(D(year, 3, 14), "Pi Day"),
        ev(D(year, 3, 23), "National Puppy Day"),
        ev(D(year, 4, 1), "April Fools' Day"),
        ev(D(year, 4, 10), "National Siblings Day"),
        ev(D(year, 4, 22), "Earth Day"),
        ev(D(year, 5, 4), "Star Wars Day"),
        ev(D(year, 5, 28), "National Burger Day"),
        ev(nth_weekday(year, 6, 4, 1), "National Donut Day"),
        ev(D(year, 6, 8), "National Best Friends Day"),
        ev(D(year, 6, 21), "National Selfie Day"),
        ev(D(year, 7, 17), "World Emoji Day"),
        ev(nth_weekday(year, 7, 2, 3), "National Hot Dog Day"),
        ev(nth_weekday(year, 7, 6, 3), "National Ice Cream Day"),
        ev(D(year, 7, 24), "International Self-Care Day"),
        ev(D(year, 7, 31), "National Avocado Day"),
        ev(nth_weekday(year, 8, 6, 1), "Friendship Day"),
        ev(D(year, 8, 26), "National Dog Day"),
        ev(D(year, 9, 19), "Talk Like a Pirate Day"),
        ev(D(year, 9, 29), "National Coffee Day"),
        ev(D(year, 10, 4), "National Taco Day"),
        ev(D(year, 10, 29), "National Cat Day"),
        ev(D(year, 11, 1), "Día de los Muertos", days=2),
        ev(D(year, 11, 13), "World Kindness Day"),
        ev(D(year, 12, 4), "National Cookie Day"),
    ]
    if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0):
        out.append(ev(D(year, 2, 29), "Leap Day"))
    return out


BUILDERS = {
    "us-california": us_california, "christian": christian, "jewish": jewish, "islamic": islamic,
    "hindu": hindu, "sikh": sikh, "buddhist": buddhist, "chinese": chinese,
    "persian": persian_days, "shopping": shopping, "marketing": marketing,
}


# --------------------------------------------------------------- calendar file

def ics_escape(text):
    return (text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n"))


def ics_fold(line):
    if len(line.encode("utf-8")) <= 75:
        return line
    pieces, current = [], ""
    for ch in line:
        limit = 75 if not pieces else 74
        if len((current + ch).encode("utf-8")) > limit:
            pieces.append(current)
            current = ch
        else:
            current += ch
    pieces.append(current)
    return "\r\n ".join(pieces)


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


# Notes layout (same rules in every calendar): why it matters, then how it's marked, then any
# timing note, then the link. One blank line between sections; nothing that repeats the title or date.
SENTENCE_END = re.compile(r"(?<!\bSt)(?<!\bMt)(?<!\bDr)(?<!\bMr)(?<!\bMs)(?<!\bJr)(?<!\bSr)(?<!\bvs)"
                          r"(?<!\.[A-Z])(?<!\s[A-Z])[.!?]\s+(?=[A-Z\"\u201c])")


def notes(*sections):
    """Join sections with one blank line between them, skipping empty ones."""
    return "\n\n".join(x.strip() for x in sections if x and x.strip())


def split_first_sentence(text):
    m = SENTENCE_END.search(text or "")
    if not m:
        return text or "", ""
    return text[:m.start() + 1].strip(), text[m.end():].strip()


def describe(e):
    """Why the day matters / how it's marked / timing / link to learn more."""
    name = e["name"]
    base = name.split(" (")[0] if name not in ABOUT else name
    why, how = split_first_sentence(ABOUT.get(name) or ABOUT.get(base) or "")
    term = WIKI.get(name) or WIKI.get(base) or re.sub(r"\s*\(.*?\)", "", name)
    link = "Learn more: https://en.wikipedia.org/w/index.php?" + urllib.parse.urlencode({"search": term, "go": "Go"})
    return notes(why, how, ("Timing: " + e["note"]) if e["note"] else "", link)


def build_ics(key, events):
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//chess-ics//Observances//EN",
        "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        "X-WR-CALNAME:" + ics_escape(TITLES[key]),
        "REFRESH-INTERVAL;VALUE=DURATION:P1D", "X-PUBLISHED-TTL:P1D",
    ]
    for e in events:
        lines += [
            "BEGIN:VEVENT",
            "UID:%s-%s-%s@chess-ics" % (key, slug(e["name"]), e["start"].strftime("%Y%m%d")),
            "DTSTAMP:20260101T000000Z",
            "DTSTART;VALUE=DATE:" + e["start"].strftime("%Y%m%d"),
            "DTEND;VALUE=DATE:" + (e["start"] + dt.timedelta(days=e["days"])).strftime("%Y%m%d"),
            "SUMMARY:" + ics_escape(PREFIX.get(key, "") + e["name"]),
            "TRANSP:TRANSPARENT",
        ]
        description = describe(e)
        if description:
            lines.append("DESCRIPTION:" + ics_escape(description))
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(ics_fold(l) for l in lines) + "\r\n"


def make(key, today):
    first, last = D(today.year - YEARS_BACK, 1, 1), D(today.year + YEARS_AHEAD, 12, 31)
    skip = {s.lower() for s in SKIP} | {s.lower() for s in CLARITY_BUILT_IN}
    found = {}
    for year in range(first.year - 1, last.year + 2):
        try:
            events = BUILDERS[key](year)
        except Exception as e:
            print("  %s %d: skipped (%s)" % (key, year, e))
            continue
        for e in events:
            if first <= e["start"] <= last and e["name"].lower() not in skip:
                found[(e["name"], e["start"])] = e
    return sorted(found.values(), key=lambda e: (e["start"], e["name"]))


def main():
    today = dt.date.today()
    os.makedirs(OUT_DIR, exist_ok=True)
    problems = 0
    for key, on in CALENDARS.items():
        if not on or key not in BUILDERS:
            continue
        events = make(key, today)
        if not events:
            print("WARNING: %s came out empty, left unchanged" % key, file=sys.stderr)
            problems += 1
            continue
        path = os.path.join(OUT_DIR, key + ".ics")
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(build_ics(key, events))
        upcoming = [e for e in events if e["start"] >= today][:3]
        print("%-14s %3d days  next: %s" % (key, len(events), ", ".join(
            "%s %s" % (e["start"].strftime("%b %d"), e["name"]) for e in upcoming)))
    if problems:
        sys.exit(1)


if __name__ == "__main__":
    main()
