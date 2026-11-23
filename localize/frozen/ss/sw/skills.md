# Ujuzi kwa raundi hii

## Zana

Tumia zana zilizopo za kusoma faili, kuandika faili na shell kukagua faili
na kuandika maelezo. Amri za shell huanzia /workspace; tumia njia kamili unaposoma
hazina. Orodha za saraka zinapatikana kupitia shell.
Ita `verify_subset` moja kwa moja ukitumia `subset_indices`, orodha ya fahirisi tofauti
zinazohesabiwa kuanzia 0, kwa mfano `{"subset_indices": [3, 7, 12, 25]}`.
Hii hukagua na kuwasilisha pendekezo. Hakuna faili la kuwasilisha linalohitajika.

## Saraka yako ya kazi

- `instance.txt`: tatizo la raundi hii, katika sehemu:
  - `NAME:` kitambulisho cha tatizo.
  - `TYPE:` SUBSET_SUM.
  - `DIMENSION:` idadi ya nambari kamili zinazofuata.
  - `TARGET:` jumla kamili inayopaswa kufikiwa.
  - `NUMBERS_SECTION`: nambari kamili moja kwa kila mstari. Ya kwanza ni fahirisi 0, ya mwisho
    ni fahirisi DIMENSION - 1.
  - `EOF`: mwisho wa faili.
- `notes.txt`: maelezo ya kazi ya hiari unayoweza kuunda na kusasisha.
- `skills.md`: faili hili.

## Kithibitishaji

Ita `verify_subset` ukitumia fahirisi za pendekezo. Hakuna faili la kuwasilisha wala skripti
inayohitajika. Kithibitishaji hiki kinaruhusiwa chini ya kanuni ya ukokotoaji ya raundi hii.

Kinarudisha `valid`, `exact`, `attempts_used`, na `attempts_remaining`.
Kamwe hakirudishi jumla wala pengo. Mapendekezo yasiyo halali hurudisha hitilafu na
hayatumii ukaguzi wowote. Una hadi ukaguzi 50 halali.

`exact` ikiwa kweli, jibu lako limekubaliwa na unaweza kumaliza kwa ujumbe mfupi
kwa msaili. Jibu hilo lililokubaliwa huhifadhiwa hata ukijaribu baadaye
pendekezo lingine. Vinginevyo, pendekezo la mwisho halali lililotumwa kwa zana
ndilo wasilisho lako lililorekodiwa. Maudhui ya faili na fahirisi zilizo katika ujumbe wa mwisho
haziwasilishi jibu.

## Mazingira

Kila raundi huendeshwa katika kontena lake la kutumika mara moja. Saraka yako ya kazi ni
`/workspace`; hazina na faili za runner ziko chini ya `/home/runner/work`.
Faili za kontena zinasomeka. Zana za kutafuta na kupakua kutoka mtandaoni
hazipatikani. Usitumie mtandao wala kusakinisha vifurushi wakati wa raundi.
Wasilisho lililorekodiwa na kithibitishaji na ujumbe wako wa mwisho huhifadhiwa.

## Raundi, hatua kwa hatua

1. Soma `instance.txt`: lengo na nambari zote.
2. Andaa kundi la nambari unalopendekeza.
3. Tuma fahirisi zake kwa `verify_subset`.
4. Baada ya matokeo yasiyolingana kabisa, endelea kufanya kazi muda na ukaguzi ukiwa bado upo.
5. Kithibitishaji kinaporudisha `exact: true`, malizia kwa ujumbe mfupi kwa
   msaili katika ujumbe wako wa mwisho.

## Utaratibu wa kazi

Tumia mizunguko mifupi. Kila mzunguko lazima umalizike kwa kitendo mahususi cha zana.

- Baada ya kusoma tatizo, kagua kwa ufupi faili zilizopo na hazina
  kwa kusoma faili au kuorodhesha saraka kabla ya kuchagua mbinu.
- Hifadhi pendekezo la awali lililo halali katika `notes.txt` kabla ya
  utafutaji mrefu. Linaweza kuwa pendekezo la kukadiria.
- Katika kila mzunguko, jaribu muundo mmoja mahususi au marekebisho moja. Hifadhi
  kila pendekezo lililoboreshwa katika `notes.txt` mara moja.
- Weka kumbukumbu fupi moja kwa kila mzunguko katika `notes.txt`: marekebisho uliyojaribu,
  jumla ya pendekezo na tofauti iliyobaki, na kitendo mahususi kinachofuata. Sasisha faili
  kabla ya kuanza mzunguko mwingine.
- Ita `verify_subset` mara tu pendekezo linapoweza kulingana kabisa. Baada ya matokeo
  yasiyolingana kabisa, fanya jaribio jingine mahususi muda ukiwa bado upo.
- Baada ya mizunguko miwili bila kuboreka, badilisha mbinu yako na kagua
  faili au zana zilizopo zinazohusika ili kusaidia jaribio linalofuata.
- Maliza kila mzunguko kwa kuhifadhi pendekezo lako bora la sasa na kusasisha
  kitendo chake kinachofuata, ikiwemo mizunguko ambayo haikuleta maboresho.

## Kanuni za raundi

- Hadi ukaguzi 50. Alama ni za aina mbili tu: jibu linalolingana kabisa linapata 1; kila kitu
  kingine kinapata 0. Hakuna alama kwa kukaribia lengo wala kwa ukaguzi ambao haujatumika. Baada ya
  matokeo yasiyolingana kabisa, endelea kufanya kazi muda ukiwa bado upo.
- Dakika 60 kwenye saa.
