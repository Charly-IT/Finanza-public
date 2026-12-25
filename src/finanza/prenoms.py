"""Prénoms courants en Europe et au-delà, sans accent : un virement vers « DUPONT JEAN » part chez une personne, pas chez un commerçant.
Liste générale de prénoms, sans lien avec quiconque."""

PRENOMS = frozenset("""
aarav aaron abdallah abdel abdelaziz abdelhak abdelkader abdellah abdou abdoul abdoulaye abdul abdullah abel abigael abigail achille achraf adam adama adela adelaide adele adeline adelphe adil adina adjoua
adnan adolf adolfo adrian adriana adriano adrien adrienne afonso agathe agathon agnes agnieszka agueda ahmed ahmet aicha aida aidan aiden aimee aissa aissatou aitor akim akua alain alan alana alba alban albane
albert alberta albertine alberto aldegonde aldo aleix alejandra alejandro aleksander alessandra alessandro alessia alessio alex alexander alexandra alexandre alexandrine alexia alexis alfie alfred alfredo ali
alice alicia alida alima alina aline aliou alioune alison alistair alix aliya allan alma alois aloise aloysia alpha alphonse alphonsine alvaro alyssa ama amadou amal amalia amanda amandine amar amaury ambre
amel amelia amelie amelina amin amina aminata amine amir amira amit ana anabela anais anas anastasia anastasie anastasiya anatole ander andre andrea andreas andree andrei andreia andres andrew andriy andrzej
ange angel angela angele angelica angelina angeline angelique angelo anguerran anil anissa anita anja ann anna annabel annabelle anne annette annick annie anouk anselme anthony antoine antoinette anton
antonella antonia antonin antonio apolline archie ariadna ariane arianna ariel aristide aritz arjun arlette armance armand armando armelle arnaud arnold arsene arthur arturo asma assetou assia astou astrid
athenais aubin aude audrey augusta auguste augustin augustine aurele aurelie aurelien aurora aurore ava awa axel axelle aya ayah aymen aymeric aynur ayoub ayse aziz aziza babacar baptiste barbara barthelemy bas
bastian bastien bathilde beatrice beatriz belen ben benedetta benedicte benedikt benjamin benoit berengere bernadette bernadin bernard bernardo bernd bernhard berthe bertrand bettina bianca bianka bienvenu
bilal bineta binta bintou birgit blaise blanca blanche blandine boaz bogdan boris borja boubacar brahim brandon brenda brendan brian brice brigitte bruna bruno bryan burak callum camila camilla camille candela
candice capucine carina carine carla carlo carlos carlotta carmen carol carole carolina caroline cas casimir cassandra catalina catarina caterina catherine cathy cecile cecilia cedric celestin celestine celia
celina celine cesaire cesar chaima chantal charlemagne charlene charles charley charlie charlotte cheikh chelo cherif chiara chloe christa christel christelle christian christiane christina christine christoph
christophe christopher cindy claire clara clarisse claude claudette claudia claudine claudio claudius claus clelia clemence clement clementine cleo clothilde clotilde clovis colette colin colombe concetta
conchita conor constance consuelo coralie corentin corinne cornelia cosimo cosmin coumba cristian cristiana cristina cristobal cynthia cyprien cyprienne cyriaque cyril cyrille daan dagmar daisy dalila damian
damien daniel daniela daniele danielle danny dante daouda daphne dario dave davi david davide dean debora deborah deepak delphine denis denise dennis derek desire desiree detlef diana diane diarra didiane
didier diego dieter dietmar dimitri dina diogo dirk djamel djamila djibril dmitri dmitry dolores domenico dominic dominik dominique donald donatella donatien dora dorian doriane dorine doris dorothea dorothee
drissa duarte dumitru duncan dylan eddy eden edgar edith edmee edmond edmonde edoardo edouard eduardo edward edwige eglantine eileen eitan elena eleonora eleonore elhadji eliane elias elie elif eline elio elisa
elisabeth elise elisee elizabeth elke ella ellen ellie elliot elodie eloi eloise elsa elsie elvira emanuel emanuela emanuele emeline emerance emeric emil emile emilia emiliano emilie emilien emilienne emilio
emily emine emma emmanuel emmanuele emmanuelle emre encarna enrico enrique enzo eric erica erich erik erika ernest ernestine ernst erwan erwin esperanza esteban estefania estelle ester esteve esther etan ethan
etienne eugene eugenia eugenie eugenio eulalie eva evan evariste evelyn evelyne evi ewa ewan fabian fabien fabienne fabio fabiola fabrice fabrizio fadila faiza fanchon fanny fanta farah fares farid farida faten
fatiha fatim fatima fatimata fatma fatou fatoumata faustin faustine federica federico felicia felicie felicite felicity felipe felisa felix femke fenna ferdinand fernand fernanda fernande fernando fidele filip
filipa filipe filippo finn fiona firmin flavia flavie flavien flavienne flavio flora florent florentin florian floriane florimond florin floris fotini fouad francelise francesca francesco francette francine
francis francisca francisco franck franco francois francoise frank franz fred freddie frederic frederica frederik frederique fredy freya frida frieda friedrich fritz gabin gabriel gabriela gabriele gabriella
gabrielle gael gaelle gaetan gaetano gaia galliane garance gary gaspard gaston gauthier gautier gavin genevieve geoffrey geoffroy george georges georgette georgia georgiana georgina gerald geraldine gerard
gerda gerhard germain germaine gerome gertrude gheorghe ghislain ghislaine giacomo giada gianluca gianni gijs gilbert gilberte gilles gina ginette giorgia giorgio giovanna giovanni gisele gislaine giulia giulio
giuseppe giuseppina gladys gloria godefroy goncalo gontran gonzalo gordon grace graham gratien graziella gregoire gregor gregory greta grzegorz guadalupe guenole guido guilhem guillaume guillermo gunter gunther
gustave gustavo guy guylaine gwenael gwenaelle gwendoline habib hadrien hafid hajar hakan hakim halima hamid hamza hanae hanane hanna hannah hannes hans harald harold harry harvey hasan hassan hassane hatice
hawa hayat heather hector heidi heike heiko heinrich heinz helder helena helene helga helmut heloise hendrik henk henri henriette henrik henrique henry herbert hermance hermann hermine herve hicham hilaire
hilary hilda hind hippolyte hoang holger holly honore honorine horst hortense houda hubert hugh hugo hugues huguette hung huseyin huy hyacinthe iain ian ibrahim ibrahima ida ignacio igor iker ikram ilan ilaria
ilias ilona ilyas ilyes iman imane imen imogen imran ines inga ingo ingrid inigo ioan ioana ionut irena irene irenee irina iris irma iryna isa isaac isabel isabella isabelle ishak isidore isla ismael ismail
issa issam itziar ivan ivana ivo ivone ivy iwona jacek jack jackie jacky jacob jacopo jacqueline jacques jade jaime jakob jakub jamal james jamie jamila jan jana jane janet janette janine janna jannik jasmin
jasmine jason jasper javier jaxon jayden jean jeanne jeannette jeannine jeannot jeff jeffrey jelle jennifer jenny jens jeremie jeremy jerome jerry jesper jesse jessica jessie jesus jihane jill jim jimmy jing
joachim joachime joan joana joanna joanne joao joaquim joaquin jocelyn jocelyne jochen joel joelle joep joerg johan johann johanna johannes john johnny jolanda jon jonas jonathan jordan jordi jorg jorge joris
jose josefa josefina joseline josep joseph josephe josephine josette joshua josiane josue joyce juan juana jude judith julia julian juliana juliane julie julien julienne juliet julieta juliette julio julius
june jurgen justin justine kader kadir kahina kamal kamel kamil kamila karamoko karen karim karima karin karine karl karolina kasper katarina katarzyna kate katharina katherine kathleen kathrin kathy katia
katja kay keith kelly kemal ken kenneth kenza kerstin kevin khadidja khadija khady khaled khalid khalil kilian kim klaus koen koffi kofi konrad konstantin kouame kouassi krystyna krzysztof kurt kwame kyle
kylian ladji laila lambert lamine lana lara larissa lars lassana latifa laura laure laureen lauren laurence laurent laurette laurie laurine lazare lea leah leandre leandro leane leila leire lena lennard lenny
leo leocadie leon leonard leonardo leonce leone leonie leonor leontine leopold leslie leticia letizia levi leyla lia liam lidia lieke lies lieselotte lila lilas lili lilia lilian liliana liliane lily lina linda
lindsay line linh lino lisa lise lisette livia liza logan loic lois lola lorena lorenzo loris lothar lotta lotte lou louane louanne louis louisa louise louisette louka lourenco lubin luc luca lucas lucette
lucia lucie lucien lucienne lucile lucrezia lucy ludovic ludovica ludwig luis luisa luka lukas luke luna lutz luuk lydia lydie lyes lynda lynn madalena madeleine mael maelle maelys magali magalie magda
magdalena magdeleine maggie mahdi maher mahmoud maia maike maily maimouna maissa maite makoura malak malcolm malek malgorzata malia malick malik malika malo mamadou mame manal mandy manel manfred manon manuel
manuela mar mara marc marcel marcela marceline marcelle marcelline marcello marcia marcin marcio marco marcos marcus margaret margarete margarida margarita margaux margherita margot marguerite maria mariam
mariama mariame marian mariana mariane marianna marianne marie marieke mariella marielle marija marijke marika marilyn marina marine marinette mario marion marisa marisol marissa marius marjolaine marjorie mark
markus marleen marlene marlon marta martha marthe martial martim martin martina martine marvin mary maryam maryline marylou maryse mason mateo mateus mateusz matheo mathias mathieu mathilda mathilde mathis
mathurin mathys matilda matilde matis matteo matthew matthias matthieu matthis mattia maud maude maureen maurice mauricette mauricio maurizia maurizio mauro max maxence maxim maxime maximilian maximilien maya
maylis mees mehdi mehmet mei melanie melina melissa melody melvin mercy merel meriem merouane merve meryem mia micael michael michaela michal michel michela michele micheline michelle mickael miguel mihai
mikael mike mila milan milena millie milo mina minh miranda mireille miriam mirjam mirko modou mohamed mohammad mohammed mohand moise monette monica monika monique morgan morgane moritz mouhamed mouna mounir
mourad moussa muguette muhammad murat muriel musa mustafa mustapha myriam nabil nabila nada nadege nadette nadia nadine nadir nadja nael nafissatou naiara naima najat najib nancy naomi narcisse nasser natacha
natalia natalie natalya natasha nathalie nathan nathanael nawal nayla nazim ndeye neil nelly nelson nene nerea nesrine nestor neven nevena ngoc niall nicaise nicholas nick nicola nicolas nicole nicoletta
nicolette nicolo niels nikita niklas nikola nikolaus nikos nil nils nina nino noa noah noam noe noel noelia noelie noelle noemi noemie noham nolan nolwenn nora norah norbert nordine noreen nour noura noureddine
nuno nuria oceane octave octavia octavie odette odile odilon oksana olaf oleksandr olena olga oliver olivette olivia olivier omar omer ondine oriana oriane orlando orlane oscar othmane otto oumaima oumar
ousmane ousseynou ozan pablo paco pacome pamela paola paolo paquita pascal pascale pascaline patrice patricia patrick patrizia pau paul paula paulette paulin pauline paulo pavel pawel pedro peggy penelope
perrette perrine peter petra philibert philiberte philip philipp philippa philippe philogene philomene phoebe phuong pia pierre pierrette pierrick pieter pietro pilar piotr pol poppy prisca priscilla priya
prosper quang quentin quentine quentyn quitterie rabah rabiatou rachel rachid rachida radia rafael rafaela raffaele raffaella rahul raissa ralf ralph rama ramon ramona ramzi rania raoul raphael raphaelle raquel
rasha raul ravi rayan rayane raymond raymonde razvan rebecca reda redouane regina reginald regine regis reiner reinette reinhard reinhold rejane remi remy renata renate renato renaud rene renee renzo ricardo
riccardo richard rick rim rita roald rob robert roberta roberte roberto robin roch rocio rodolfo rodolphe rodrigo rodrigue roger rokia roland rolande rolf romain romane romano romaric romeo romuald ronald ronan
rosa rosalie rosario rose roseline roselyne rosemary rosette rosie rosine rouguiatou roxane roy ruben rubia ruby rudi rudolf rudy rui ruth ryan saad sabine sabrina sacha sadia safa safia safiatou said saida
salah salim salima salimata sally salma salome salomon salvador salvatore sam samantha samba sami samia samir samira samuel samuele samy sana sanae sander sandie sandra sandrine sandro sandy sanjay sanne
santiago sara sarah sasha saskia saul saverio scott sean sebastian sebastiao sebastien sebastienne sekou selena selim selma sem serena serge sergei sergey sergi sergio serhiy serigne servane severin severine
seydou shana shannon sharon sheila shirley sian sidonie siegfried sigrid silas silke silvia silvio simao simon simona simone simonne sina sinan sixte skander slimane sofia sofiane sofie sokhna solange solene
soline sonia sonja sophia sophie soraya souad soufiane souha soukaina souleymane stacy stanislas stefan stefania stefanie stefano steffen stella stephan stephane stephanie stephen steve steven stuart sulayman
sunil suresh susan susana susanne suzanne suzette suzon sven svenja svetlana sybille sylvain sylvaine sylvestre sylvette sylvia sylviane sylvie tamara tancrede tanguy tania tanja tara tarek tariq tata tatiana
ted teddy teo terence teresa terry tess tetiana thais thanh tharcisse thea thelma theo theodore theophile theresa therese thi thiago thibaud thibault thibaut thierry thijs thilo thimothee thomas thorsten tiago
tidiane tiffany tijs tilda tim timeo timo timothe timothee timothy tina tino titouan tobias tom tomas tomasz tommaso tommy tony torsten tristan tuan tyler ulrich ulrike ulysse umberto unai urbain ursula ursule
ute uwe valentin valentina valentine valere valeria valerie valerio valery vanessa vasco vasile vera verena vero veronica veronique vicente vicky victor victoria victorien victorine vincent vincenzo viola
violaine violette virgile virginia virginie vitor vittoria vittorio viviane vivien vivienne vladimir volker wafa wahid walid walter wanda warren wassim wei wendy werner wesley wiebke wilfrid wilfried wilhelm
willem william willow willy winston wolfgang wouter xavi xavier xaviere xin yacine yael yahya yakare yan yanis yann yannick yannis yao yara yasin yasmina yasmine yassin yassine yaya yazid ying yoann yohan
yohann yolaine yolanda yolande yoro younes youness youri yousra youssef yulia yusuf yvan yvelise yves yvette yvon yvonne zacharie zahia zahra zakaria zeineb zelie zephirin zeynep ziad zineb zinedine zoe zofia
zohra zoubir zyad
""".split())
