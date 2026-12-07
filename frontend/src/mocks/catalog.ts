import type {
  GenreOption,
  Movie,
  MovieReviewsQueryParams,
  MoviesQueryParams,
  PaginatedResponse,
  Review,
} from '../types/catalog'
import { toMovieSlug } from '../utils/slug'

export const GENRE_OPTIONS: GenreOption[] = [
  { value: 'Action', label: 'Acción' },
  { value: 'Adventure', label: 'Aventura' },
  { value: 'Animation', label: 'Animación' },
  { value: 'Comedy', label: 'Comedia' },
  { value: 'Crime', label: 'Crimen' },
  { value: 'Documentary', label: 'Documental' },
  { value: 'Drama', label: 'Drama' },
  { value: 'Horror', label: 'Terror' },
  { value: 'Mystery', label: 'Misterio' },
  { value: 'Romance', label: 'Romance' },
  { value: 'Sci-Fi', label: 'Ciencia Ficción' },
  { value: 'Thriller', label: 'Suspenso' },
]

export const GENRE_LABELS: Record<string, string> = Object.fromEntries(
  GENRE_OPTIONS.map((option) => [option.value, option.label]),
)

export function getGenreLabel(genre: string): string {
  return GENRE_LABELS[genre] ?? genre
}

export const MOCK_MOVIES: Movie[] = [
  {
    id: '64f000000000000000000001',
    title: 'Blade Runner',
    year: 1982,
    runtime: 117,
    genres: ['Sci-Fi', 'Thriller'],
    directors: ['Ridley Scott'],
    cast: ['Harrison Ford', 'Rutger Hauer', 'Sean Young'],
    plot: 'A blade runner must pursue and terminate four replicants who stole a ship in space.',
    fullplot:
      'In a cyberpunk vision of the future, a blade runner is forced out of retirement to hunt four replicants who returned to Earth seeking their creator.',
    poster: null,
    imdb: { rating: 8.2, votes: 419589 },
    released: '1982-06-25T00:00:00Z',
    rated: 'R',
  },
  {
    id: '64f000000000000000000002',
    title: 'The Quiet Town',
    year: 2020,
    runtime: 95,
    genres: ['Drama', 'Mystery'],
    directors: ['Elena Morales'],
    cast: ['Clara Soto', 'Tomás Vega'],
    plot: 'A small town mystery seen through the eyes of its youngest detective.',
    fullplot:
      'When an unexpected disappearance shakes a quiet coastal community, a young local investigator uncovers decades-old secrets.',
    poster: null,
    imdb: { rating: 6.5, votes: 1200 },
    released: '2020-01-17T00:00:00Z',
    rated: 'PG-13',
  },
  {
    id: '64f000000000000000000003',
    title: 'Interstellar',
    year: 2014,
    runtime: 169,
    genres: ['Sci-Fi', 'Drama', 'Adventure'],
    directors: ['Christopher Nolan'],
    cast: ['Matthew McConaughey', 'Anne Hathaway', 'Jessica Chastain'],
    plot: 'A team of explorers travel through a wormhole in space in an attempt to ensure humanity survival.',
    fullplot:
      'In Earth future, a global crop blight and second Dust Bowl are slowly rendering the planet uninhabitable. A former NASA pilot leads an interstellar mission through a newly discovered wormhole.',
    poster: null,
    imdb: { rating: 8.7, votes: 2100000 },
    released: '2014-11-07T00:00:00Z',
    rated: 'PG-13',
  },
  {
    id: '64f000000000000000000004',
    title: 'Parasite',
    year: 2019,
    runtime: 132,
    genres: ['Thriller', 'Drama', 'Comedy'],
    directors: ['Bong Joon Ho'],
    cast: ['Song Kang-ho', 'Lee Sun-kyun', 'Cho Yeo-jeong'],
    plot: 'Greed and class discrimination threaten the newly formed symbiotic relationship between two families.',
    fullplot:
      'All unemployed, the Kim family takes peculiar interest in the wealthy and glamorous Parks for their livelihood until they get entangled in an unexpected incident.',
    poster: null,
    imdb: { rating: 8.5, votes: 950000 },
    released: '2019-05-30T00:00:00Z',
    rated: 'R',
  },
  {
    id: '64f000000000000000000005',
    title: 'The Dark Knight',
    year: 2008,
    runtime: 152,
    genres: ['Action', 'Crime', 'Drama'],
    directors: ['Christopher Nolan'],
    cast: ['Christian Bale', 'Heath Ledger', 'Aaron Eckhart'],
    plot: 'When the menace known as the Joker wreaks havoc on Gotham, Batman must accept one of his greatest tests.',
    fullplot:
      'With the help of allies Lt. Jim Gordon and DA Harvey Dent, Batman sets out to dismantle the remaining criminal organizations that plague Gotham City.',
    poster: null,
    imdb: { rating: 9.0, votes: 2850000 },
    released: '2008-07-18T00:00:00Z',
    rated: 'PG-13',
  },
  {
    id: '64f000000000000000000006',
    title: 'Spirited Away',
    year: 2001,
    runtime: 125,
    genres: ['Animation', 'Adventure'],
    directors: ['Hayao Miyazaki'],
    cast: ['Rumi Hiiragi', 'Miyu Irino', 'Mari Natsuki'],
    plot: 'During her family move to the suburbs, a sullen ten-year-old girl wanders into a world ruled by spirits.',
    fullplot:
      'Chihiro must work in a magical bathhouse to free herself and her parents after they are transformed in a mysterious spirit realm.',
    poster: null,
    imdb: { rating: 8.6, votes: 840000 },
    released: '2001-07-20T00:00:00Z',
    rated: 'PG',
  },
  {
    id: '64f000000000000000000007',
    title: 'Inception',
    year: 2010,
    runtime: 148,
    genres: ['Action', 'Sci-Fi', 'Thriller'],
    directors: ['Christopher Nolan'],
    cast: ['Leonardo DiCaprio', 'Joseph Gordon-Levitt', 'Elliot Page'],
    plot: 'A thief who steals corporate secrets through dream-sharing technology is given the inverse task of planting an idea.',
    fullplot:
      'Dom Cobb is a skilled extractor who enters people dreams. Offered a chance to clear his criminal history, he assembles a team to perform inception.',
    poster: null,
    imdb: { rating: 8.8, votes: 2550000 },
    released: '2010-07-16T00:00:00Z',
    rated: 'PG-13',
  },
  {
    id: '64f000000000000000000008',
    title: 'The Grand Budapest Hotel',
    year: 2014,
    runtime: 99,
    genres: ['Comedy', 'Adventure', 'Crime'],
    directors: ['Wes Anderson'],
    cast: ['Ralph Fiennes', 'Tony Revolori', 'Saoirse Ronan'],
    plot: 'A writer encounters the owner of an aging high-class hotel who tells him of his early years serving as a lobby boy.',
    fullplot:
      'The adventures of Gustave H, a legendary concierge at a famous European hotel between the wars, and Zero Moustafa, the lobby boy who becomes his most trusted friend.',
    poster: null,
    imdb: { rating: 8.1, votes: 880000 },
    released: '2014-03-28T00:00:00Z',
    rated: 'R',
  },
  {
    id: '64f000000000000000000009',
    title: 'Get Out',
    year: 2017,
    runtime: 104,
    genres: ['Horror', 'Mystery', 'Thriller'],
    directors: ['Jordan Peele'],
    cast: ['Daniel Kaluuya', 'Allison Williams', 'Bradley Whitford'],
    plot: 'A young photographer visits his girlfriend parents for the weekend, where his simmering uneasiness grows.',
    fullplot:
      'Chris attends a weekend getaway at the estate of his girlfriend family, only to uncover a disturbing truth hidden beneath their polite facade.',
    poster: null,
    imdb: { rating: 7.8, votes: 690000 },
    released: '2017-02-24T00:00:00Z',
    rated: 'R',
  },
  {
    id: '64f000000000000000000010',
    title: 'The Matrix',
    year: 1999,
    runtime: 136,
    genres: ['Action', 'Sci-Fi'],
    directors: ['Lana Wachowski', 'Lilly Wachowski'],
    cast: ['Keanu Reeves', 'Laurence Fishburne', 'Carrie-Anne Moss'],
    plot: 'A computer hacker learns from mysterious rebels about the true nature of his reality.',
    fullplot:
      'Thomas Anderson discovers that humanity is trapped inside a simulated reality created by intelligent machines and joins the rebellion.',
    poster: null,
    imdb: { rating: 8.7, votes: 2050000 },
    released: '1999-03-31T00:00:00Z',
    rated: 'R',
  },
  {
    id: '64f000000000000000000011',
    title: 'Whiplash',
    year: 2014,
    runtime: 106,
    genres: ['Drama'],
    directors: ['Damien Chazelle'],
    cast: ['Miles Teller', 'J.K. Simmons', 'Melissa Benoist'],
    plot: 'A promising young drummer enrolls at a cut-throat music conservatory where his dreams are mentored by an intense instructor.',
    fullplot:
      'Andrew Neiman pursues perfection as a jazz drummer under the ruthless guidance of conductor Terence Fletcher.',
    poster: null,
    imdb: { rating: 8.5, votes: 980000 },
    released: '2014-10-10T00:00:00Z',
    rated: 'R',
  },
  {
    id: '64f000000000000000000012',
    title: 'Arrival',
    year: 2016,
    runtime: 116,
    genres: ['Sci-Fi', 'Drama', 'Mystery'],
    directors: ['Denis Villeneuve'],
    cast: ['Amy Adams', 'Jeremy Renner', 'Forest Whitaker'],
    plot: 'A linguist works with the military to communicate with alien lifeforms after twelve mysterious spacecraft appear.',
    fullplot:
      'Dr. Louise Banks races against time to decipher an extraterrestrial language before global tensions escalate into conflict.',
    poster: null,
    imdb: { rating: 7.9, votes: 770000 },
    released: '2016-11-11T00:00:00Z',
    rated: 'PG-13',
  },
  {
    id: '64f000000000000000000013',
    title: 'Mad Max: Fury Road',
    year: 2015,
    runtime: 120,
    genres: ['Action', 'Adventure', 'Sci-Fi'],
    directors: ['George Miller'],
    cast: ['Tom Hardy', 'Charlize Theron', 'Nicholas Hoult'],
    plot: 'In a post-apocalyptic wasteland, a woman rebels against a tyrannical ruler in search of her homeland.',
    fullplot:
      'Haunted by his turbulent past, Max Rockatansky is swept up in a high-octane chase across the desert alongside Imperator Furiosa.',
    poster: null,
    imdb: { rating: 8.1, votes: 1100000 },
    released: '2015-05-15T00:00:00Z',
    rated: 'R',
  },
  {
    id: '64f000000000000000000014',
    title: 'The Godfather',
    year: 1972,
    runtime: 175,
    genres: ['Crime', 'Drama'],
    directors: ['Francis Ford Coppola'],
    cast: ['Marlon Brando', 'Al Pacino', 'James Caan'],
    plot: 'The aging patriarch of an organized crime dynasty transfers control of his clandestine empire to his reluctant youngest son.',
    fullplot:
      'Don Vito Corleone navigates loyalty, power, and family honor in post-war New York while his son Michael is drawn into the family business.',
    poster: null,
    imdb: { rating: 9.2, votes: 2000000 },
    released: '1972-03-24T00:00:00Z',
    rated: 'R',
  },
  {
    id: '64f000000000000000000015',
    title: 'Pulp Fiction',
    year: 1994,
    runtime: 154,
    genres: ['Crime', 'Drama'],
    directors: ['Quentin Tarantino'],
    cast: ['John Travolta', 'Uma Thurman', 'Samuel L. Jackson'],
    plot: 'The lives of two mob hitmen, a boxer, and a pair of diner bandits intertwine in four tales of violence and redemption.',
    fullplot:
      'Interwoven stories unfold across Los Angeles with dark humor, razor-sharp dialogue, and unexpected twists.',
    poster: null,
    imdb: { rating: 8.9, votes: 2200000 },
    released: '1994-10-14T00:00:00Z',
    rated: 'R',
  },
  {
    id: '64f000000000000000000016',
    title: 'La La Land',
    year: 2016,
    runtime: 128,
    genres: ['Romance', 'Drama', 'Comedy'],
    directors: ['Damien Chazelle'],
    cast: ['Ryan Gosling', 'Emma Stone', 'John Legend'],
    plot: 'While navigating their careers in Los Angeles, a pianist and an actress fall in love while attempting to reconcile their aspirations.',
    fullplot:
      'Mia and Sebastian chase artistic dreams in modern-day Los Angeles as success tests the fragile balance of their relationship.',
    poster: null,
    imdb: { rating: 8.0, votes: 670000 },
    released: '2016-12-09T00:00:00Z',
    rated: 'PG-13',
  },
  {
    id: '64f000000000000000000017',
    title: 'Alien',
    year: 1979,
    runtime: 117,
    genres: ['Horror', 'Sci-Fi'],
    directors: ['Ridley Scott'],
    cast: ['Sigourney Weaver', 'Tom Skerritt', 'John Hurt'],
    plot: 'The crew of a commercial spacecraft encounters a deadly lifeform after investigating an unknown transmission.',
    fullplot:
      'Aboard the towing vessel Nostromo, Ellen Ripley and her crewmates fight for survival against a relentless organism.',
    poster: null,
    imdb: { rating: 8.5, votes: 950000 },
    released: '1979-05-25T00:00:00Z',
    rated: 'R',
  },
  {
    id: '64f000000000000000000018',
    title: 'Knives Out',
    year: 2019,
    runtime: 130,
    genres: ['Mystery', 'Comedy', 'Crime'],
    directors: ['Rian Johnson'],
    cast: ['Daniel Craig', 'Ana de Armas', 'Chris Evans'],
    plot: 'A detective investigates the death of the patriarch of an eccentric, combative family.',
    fullplot:
      'Renowned sleuth Benoit Blanc unravels a web of red herrings and self-serving lies after mystery novelist Harlan Thrombey dies at his estate.',
    poster: null,
    imdb: { rating: 7.9, votes: 780000 },
    released: '2019-11-27T00:00:00Z',
    rated: 'PG-13',
  },
  {
    id: '64f000000000000000000019',
    title: 'Free Solo',
    year: 2018,
    runtime: 100,
    genres: ['Documentary', 'Adventure'],
    directors: ['Elizabeth Chai Vasarhelyi', 'Jimmy Chin'],
    cast: ['Alex Honnold', 'Tommy Caldwell', 'Jimmy Chin'],
    plot: 'Follow Alex Honnold as he becomes the first person to ever free solo climb El Capitan.',
    fullplot:
      'An intimate portrait of climber Alex Honnold preparing physically and mentally to scale Yosemite 3,000-foot El Capitan without a rope.',
    poster: null,
    imdb: { rating: 8.1, votes: 72000 },
    released: '2018-09-28T00:00:00Z',
    rated: 'PG-13',
  },
  {
    id: '64f000000000000000000020',
    title: 'Se7en',
    year: 1995,
    runtime: 127,
    genres: ['Crime', 'Mystery', 'Thriller'],
    directors: ['David Fincher'],
    cast: ['Morgan Freeman', 'Brad Pitt', 'Gwyneth Paltrow'],
    plot: 'Two detectives, a rookie and a veteran, hunt a serial killer who uses the seven deadly sins as his motives.',
    fullplot:
      'Detective Somerset and his newly transferred partner David Mills follow a calculated trail of clues through a rain-drenched city.',
    poster: null,
    imdb: { rating: 8.6, votes: 1800000 },
    released: '1995-09-22T00:00:00Z',
    rated: 'R',
  },
  {
    id: '64f000000000000000000021',
    title: 'Her',
    year: 2013,
    runtime: 126,
    genres: ['Romance', 'Sci-Fi', 'Drama'],
    directors: ['Spike Jonze'],
    cast: ['Joaquin Phoenix', 'Scarlett Johansson', 'Amy Adams'],
    plot: 'In a near future, a lonely writer develops an unlikely relationship with an operating system designed to meet his every need.',
    fullplot:
      'Theodore Twombly finds unexpected connection and self-discovery while conversing with Samantha, an evolving artificial intelligence.',
    poster: null,
    imdb: { rating: 8.0, votes: 670000 },
    released: '2013-12-18T00:00:00Z',
    rated: 'R',
  },
  {
    id: '64f000000000000000000022',
    title: 'Toy Story',
    year: 1995,
    runtime: 81,
    genres: ['Animation', 'Comedy', 'Adventure'],
    directors: ['John Lasseter'],
    cast: ['Tom Hanks', 'Tim Allen', 'Don Rickles'],
    plot: 'A cowboy doll is profoundly threatened and jealous when a new spaceman action figure supplants him as top toy.',
    fullplot:
      'Woody and Buzz Lightyear must put aside their rivalry and work together to return to Andy room before the family moves.',
    poster: null,
    imdb: { rating: 8.3, votes: 1070000 },
    released: '1995-11-22T00:00:00Z',
    rated: 'G',
  },
  {
    id: '64f000000000000000000023',
    title: 'The Shining',
    year: 1980,
    runtime: 146,
    genres: ['Horror', 'Drama'],
    directors: ['Stanley Kubrick'],
    cast: ['Jack Nicholson', 'Shelley Duvall', 'Danny Lloyd'],
    plot: 'A family heads to an isolated hotel for the winter where a sinister presence influences the father into violence.',
    fullplot:
      'Jack Torrance takes a winter caretaker job at the Overlook Hotel, where isolation and eerie visions slowly consume his sanity.',
    poster: null,
    imdb: { rating: 8.4, votes: 1110000 },
    released: '1980-05-23T00:00:00Z',
    rated: 'R',
  },
  {
    id: '64f000000000000000000024',
    title: 'Ex Machina',
    year: 2014,
    runtime: 108,
    genres: ['Sci-Fi', 'Thriller', 'Drama'],
    directors: ['Alex Garland'],
    cast: ['Domhnall Gleeson', 'Alicia Vikander', 'Oscar Isaac'],
    plot: 'A young programmer is selected to participate in a ground-breaking experiment in synthetic intelligence.',
    fullplot:
      'Caleb spends a week at a secluded mountain retreat evaluating the human qualities of Ava, a highly advanced humanoid AI.',
    poster: null,
    imdb: { rating: 7.7, votes: 590000 },
    released: '2014-04-10T00:00:00Z',
    rated: 'R',
  },
  {
    id: '64f000000000000000000025',
    title: 'Amélie',
    year: 2001,
    runtime: 122,
    genres: ['Comedy', 'Romance'],
    directors: ['Jean-Pierre Jeunet'],
    cast: ['Audrey Tautou', 'Mathieu Kassovitz', 'Rufus'],
    plot: 'An innocent and naive waitress in Paris decides to help those around her and discovers love along the way.',
    fullplot:
      'Amélie Poulain orchestrates whimsical acts of kindness across Montmartre while navigating her own shyness.',
    poster: null,
    imdb: { rating: 8.3, votes: 790000 },
    released: '2001-04-25T00:00:00Z',
    rated: 'R',
  },
  {
    id: '64f000000000000000000026',
    title: 'City of God',
    year: 2002,
    runtime: 130,
    genres: ['Crime', 'Drama'],
    directors: ['Fernando Meirelles', 'Kátia Lund'],
    cast: ['Alexandre Rodrigues', 'Leandro Firmino', 'Phellipe Haagensen'],
    plot: 'In the slums of Rio, two kids paths diverge as one struggles to become a photographer and the other a kingpin.',
    fullplot:
      'Spanning decades in Cidade de Deus, Rocket documents the rise of organized crime around him through his camera lens.',
    poster: null,
    imdb: { rating: 8.6, votes: 800000 },
    released: '2002-08-30T00:00:00Z',
    rated: 'R',
  },
  {
    id: '64f000000000000000000027',
    title: 'Dune',
    year: 2021,
    runtime: 155,
    genres: ['Sci-Fi', 'Adventure', 'Action'],
    directors: ['Denis Villeneuve'],
    cast: ['Timothée Chalamet', 'Rebecca Ferguson', 'Oscar Isaac'],
    plot: 'Paul Atreides arrives on Arrakis after his father accepts the stewardship of the dangerous desert planet.',
    fullplot:
      'Caught in a galactic power struggle over the universe most valuable resource, young Paul Atreides must confront his destiny.',
    poster: null,
    imdb: { rating: 8.0, votes: 860000 },
    released: '2021-10-22T00:00:00Z',
    rated: 'PG-13',
  },
  {
    id: '64f000000000000000000028',
    title: 'Superbad',
    year: 2007,
    runtime: 113,
    genres: ['Comedy'],
    directors: ['Greg Mottola'],
    cast: ['Jonah Hill', 'Michael Cera', 'Christopher Mintz-Plasse'],
    plot: 'Two co-dependent high school seniors are forced to deal with separation anxiety before heading off to college.',
    fullplot:
      'Seth and Evan embark on an increasingly chaotic night of misadventures in hopes of making one last memorable impression before graduation.',
    poster: null,
    imdb: { rating: 7.6, votes: 630000 },
    released: '2007-08-17T00:00:00Z',
    rated: 'R',
  },
]

export function queryMockMovies(params: MoviesQueryParams = {}): PaginatedResponse<Movie> {
  const page = Math.max(1, Math.floor(params.page ?? 1))
  const limit = Math.max(1, Math.floor(params.limit ?? 48))
  const query = (params.q ?? '').trim().toLowerCase()
  const genres = (params.genre ?? '')
    .split(',')
    .map((item) => item.trim().toLowerCase())
    .filter(Boolean)

  const filtered = MOCK_MOVIES.filter((movie) => {
    const matchesQuery = !query || movie.title.toLowerCase().includes(query)
    const matchesGenre =
      genres.length === 0 ||
      movie.genres.some((item) => genres.includes(item.toLowerCase()))
    return matchesQuery && matchesGenre
  })

  const total = filtered.length
  const totalPages = total === 0 ? 0 : Math.ceil(total / limit)
  const start = (page - 1) * limit
  const items = filtered.slice(start, start + limit)

  return {
    items,
    page,
    limit,
    total,
    totalPages,
    hasNextPage: page < totalPages,
    hasPrevPage: page > 1 && totalPages > 0,
  }
}

export const MOCK_REVIEWS: Review[] = [
  {
    id: '64f100000000000000000001',
    movieId: '64f000000000000000000001',
    userId: 'usr_0001',
    userName: 'Alice Smith',
    rating: 5,
    comment:
      'Una obra maestra visual y filosófica. La atmósfera cyberpunk de Ridley Scott y la banda sonora siguen vigentes décadas después.',
    date: '2025-11-18T21:30:00Z',
    source: 'user',
  },
  {
    id: '64f100000000000000000002',
    movieId: '64f000000000000000000001',
    userId: 'usr_0006',
    userName: 'Facundo Vera',
    rating: 4,
    comment:
      'Ritmo pausado pero hipnótico. El monólogo final de Rutger Hauer eleva toda la película.',
    date: '2025-08-04T15:10:00Z',
    source: 'dataset',
  },
  {
    id: '64f100000000000000000003',
    movieId: '64f000000000000000000001',
    userId: 'usr_0012',
    userName: 'Lucía Fernández',
    rating: 5,
    comment:
      'Cada plano parece una fotografía pensada al milímetro. Imprescindible para cualquiera que ame la ciencia ficción.',
    date: '2025-05-22T19:45:00Z',
    source: 'dataset',
  },
  {
    id: '64f100000000000000000004',
    movieId: '64f000000000000000000001',
    userId: 'usr_0019',
    userName: 'Martín Quiroga',
    rating: 4,
    comment:
      'Muy sólida en construcción de mundo y actuaciones, aunque exige paciencia en la primera mitad.',
    date: '2025-02-11T12:00:00Z',
    source: 'dataset',
    llmInference: {
      applied: true,
      model: 'qwen2.5:1.5b-instruct',
      confidence: 0.89,
      justification:
        'Valoración positiva sobre ambientación y actuaciones con matiz leve en el ritmo.',
    },
  },
  {
    id: '64f100000000000000000005',
    movieId: '64f000000000000000000001',
    userId: 'usr_0025',
    userName: 'Sofía Herrera',
    rating: 5,
    comment:
      'La vi por tercera vez y siempre descubro detalles nuevos en los diálogos y el diseño de producción.',
    date: '2024-11-02T23:15:00Z',
    source: 'dataset',
  },
  {
    id: '64f100000000000000000006',
    movieId: '64f000000000000000000001',
    userId: 'usr_0031',
    userName: 'Diego Ruiz',
    rating: 3,
    comment:
      'Técnicamente impecable, aunque la historia me pareció un poco fría en comparación con otros clásicos del género.',
    date: '2024-07-19T14:20:00Z',
    source: 'dataset',
  },
  {
    id: '64f100000000000000000007',
    movieId: '64f000000000000000000001',
    userId: 'usr_0042',
    userName: 'Carla Gómez',
    rating: 4,
    comment:
      'Excelente fotografía nocturna y cierre memorable. Un clásico que merece pantalla grande.',
    date: '2024-03-10T00:01:43Z',
    source: 'dataset',
  },
  {
    id: '64f100000000000000000008',
    movieId: '64f000000000000000000003',
    userId: 'usr_0003',
    userName: 'Carla Gómez',
    rating: 5,
    comment:
      'Emocionante de principio a fin. La música de Hans Zimmer y la escala espacial son insuperables.',
    date: '2025-10-12T20:00:00Z',
    source: 'user',
  },
  {
    id: '64f100000000000000000009',
    movieId: '64f000000000000000000003',
    userId: 'usr_0007',
    userName: 'Gabriela Núñez',
    rating: 4,
    comment:
      'Ambiciosa y conmovedora; por momentos se extiende demasiado, pero el clímax lo compensa.',
    date: '2025-04-09T17:30:00Z',
    source: 'dataset',
  },
  {
    id: '64f100000000000000000010',
    movieId: '64f000000000000000000004',
    userId: 'usr_0002',
    userName: 'Bruno Díaz',
    rating: 5,
    comment:
      'Guion milimétrico que pasa de la comedia negra al suspenso puro sin perder tensión ni un segundo.',
    date: '2025-09-25T22:10:00Z',
    source: 'dataset',
  },
  {
    id: '64f100000000000000000011',
    movieId: '64f000000000000000000005',
    userId: 'usr_0005',
    userName: 'Elena Paz',
    rating: 5,
    comment:
      'Heath Ledger compone un villano inolvidable. Sigue siendo el techo del cine de superhéroes.',
    date: '2025-07-14T18:40:00Z',
    source: 'dataset',
  },
]

export function getMockMovieById(idOrSlug: string): Movie | null {
  const normalized = idOrSlug.trim().toLowerCase()
  return (
    MOCK_MOVIES.find(
      (movie) => movie.id === idOrSlug || toMovieSlug(movie.title) === normalized,
    ) ?? null
  )
}

const initialMockReviewsSnapshot: Review[] = MOCK_REVIEWS.map((review) => ({ ...review }))

export function upsertMockReview(input: {
  movieId: string
  userId: string
  userName?: string
  rating: number
  comment: string
  date?: string
}): Review {
  const nowIso = input.date ?? new Date().toISOString()
  const existingIndex = MOCK_REVIEWS.findIndex(
    (review) => review.movieId === input.movieId && review.userId === input.userId,
  )

  if (existingIndex >= 0) {
    const updated: Review = {
      ...MOCK_REVIEWS[existingIndex],
      rating: input.rating,
      comment: input.comment,
      date: nowIso,
      source: 'user',
    }
    MOCK_REVIEWS[existingIndex] = updated
    return updated
  }

  const created: Review = {
    id: `mock-review-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    movieId: input.movieId,
    userId: input.userId,
    userName: input.userName ?? input.userId,
    rating: input.rating,
    comment: input.comment,
    date: nowIso,
    source: 'user',
  }
  MOCK_REVIEWS.unshift(created)
  return created
}

export function resetMockReviews(): void {
  MOCK_REVIEWS.splice(
    0,
    MOCK_REVIEWS.length,
    ...initialMockReviewsSnapshot.map((review) => ({ ...review })),
  )
}

export function queryMockMovieReviews(
  movieId: string,
  params: MovieReviewsQueryParams = {},
): PaginatedResponse<Review> {
  const page = Math.max(1, Math.floor(params.page ?? 1))
  const limit = Math.max(1, Math.floor(params.limit ?? 5))

  const matching = MOCK_REVIEWS.filter((review) => review.movieId === movieId).sort(
    (a, b) => new Date(b.date).getTime() - new Date(a.date).getTime(),
  )

  const total = matching.length
  const totalPages = total === 0 ? 0 : Math.ceil(total / limit)
  const start = (page - 1) * limit
  const items = matching.slice(start, start + limit)

  return {
    items,
    page,
    limit,
    total,
    totalPages,
    hasNextPage: page < totalPages,
    hasPrevPage: page > 1 && totalPages > 0,
  }
}
