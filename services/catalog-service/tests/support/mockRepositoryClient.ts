/**
 * Doble de prueba en memoria de `RepositoryClient`. Solo se usa en tests:
 * el servicio en runtime siempre usa `GraphqlRepositoryClient`.
 */
import { badRequest } from '../../src/errors/httpErrors.js';
import type {
  MovieDetail,
  MovieSummary,
  Review,
  User,
  UserReview,
  UsersResponse,
} from '../../src/schemas/contracts.js';
import type {
  GetMovieReviewsParams,
  GetMovieReviewsResult,
  GetUserReviewsParams,
  ListMoviesParams,
  ListUsersParams,
  PageResult,
  RepositoryClient,
} from '../../src/clients/repositoryClient.js';

const OBJECT_ID_REGEX = /^[a-f0-9]{24}$/i;

export const DEFAULT_MOCK_MOVIES: MovieDetail[] = [
  {
    id: '64f000000000000000000001',
    title: 'Blade Runner',
    year: 1982,
    runtime: 117,
    genres: ['Sci-Fi', 'Thriller'],
    directors: ['Ridley Scott'],
    cast: ['Harrison Ford', 'Rutger Hauer', 'Sean Young'],
    writers: ['Hampton Fancher', 'David Webb Peoples'],
    languages: ['English', 'German'],
    countries: ['USA', 'Hong Kong', 'UK'],
    plot: 'A blade runner must pursue and terminate four replicants who stole a ship in space.',
    fullplot:
      'In a cyberpunk vision of the future, a blade runner is forced out of retirement to hunt four replicants in Los Angeles.',
    poster: 'https://example.com/posters/blade-runner.jpg',
    imdb: { rating: 8.2, votes: 419589, id: 83658 },
    awards: {
      wins: 13,
      nominations: 15,
      text: 'Nominated for 2 Oscars. Another 11 wins & 15 nominations.',
    },
    metacritic: 88,
    rated: 'R',
    released: '1982-06-25T00:00:00Z',
    type: 'movie',
  },
  {
    id: '64f000000000000000000002',
    title: 'Interstellar',
    year: 2014,
    runtime: 169,
    genres: ['Adventure', 'Drama', 'Sci-Fi'],
    directors: ['Christopher Nolan'],
    cast: ['Matthew McConaughey', 'Anne Hathaway', 'Jessica Chastain'],
    writers: ['Jonathan Nolan', 'Christopher Nolan'],
    languages: ['English'],
    countries: ['USA', 'UK', 'Canada'],
    plot: 'A team of explorers travel through a wormhole in space in an attempt to ensure humanity survival.',
    fullplot:
      'A former NASA pilot leads an interstellar mission through a newly discovered wormhole to find a habitable planet.',
    poster: 'https://example.com/posters/interstellar.jpg',
    imdb: { rating: 8.7, votes: 2100000, id: 816692 },
    awards: { wins: 44, nominations: 148, text: 'Won 1 Oscar. Another 43 wins & 148 nominations.' },
    metacritic: 74,
    rated: 'PG-13',
    released: '2014-11-07T00:00:00Z',
    type: 'movie',
  },
  {
    id: '64f000000000000000000003',
    title: 'Parasite',
    year: 2019,
    runtime: 132,
    genres: ['Comedy', 'Drama', 'Thriller'],
    directors: ['Bong Joon Ho'],
    cast: ['Song Kang-ho', 'Lee Sun-kyun', 'Cho Yeo-jeong'],
    writers: ['Bong Joon Ho', 'Han Jin-won'],
    languages: ['Korean'],
    countries: ['South Korea'],
    plot: 'Greed and class discrimination threaten the newly formed symbiotic relationship between two families.',
    fullplot:
      'All unemployed, the Kim family takes peculiar interest in the wealthy Parks until they get entangled in an unexpected incident.',
    poster: 'https://example.com/posters/parasite.jpg',
    imdb: { rating: 8.5, votes: 950000, id: 6751668 },
    awards: { wins: 308, nominations: 271, text: 'Won 4 Oscars.' },
    metacritic: 96,
    rated: 'R',
    released: '2019-05-30T00:00:00Z',
    type: 'movie',
  },
  {
    id: '64f000000000000000000004',
    title: 'Sparse Movie',
    year: 2018,
    runtime: null,
    genres: [],
    directors: [],
    cast: [],
    writers: [],
    languages: [],
    countries: [],
    plot: 'A sparse document that omits optional catalog fields.',
    fullplot: null,
    poster: null,
    imdb: { rating: 5.5, votes: 120, id: 1000012 },
    awards: null,
    metacritic: null,
    rated: null,
    released: null,
    type: 'movie',
  },
  {
    id: '64f000000000000000000005',
    title: 'The Quiet Town',
    year: 2020,
    runtime: 95,
    genres: ['Drama', 'Mystery'],
    directors: ['Director One'],
    cast: ['Actor One', 'Actor Two'],
    writers: ['Writer One'],
    languages: ['English'],
    countries: ['USA'],
    plot: 'A small town mystery seen through the eyes of its youngest detective.',
    fullplot: 'A small town mystery seen through the eyes of its youngest detective.',
    poster: 'https://example.com/posters/the-quiet-town.jpg',
    imdb: { rating: 6.5, votes: 1200, id: 1000001 },
    awards: { wins: 0, nominations: 1, text: '1 nomination.' },
    metacritic: null,
    rated: 'PG-13',
    released: '2020-01-17T00:00:00Z',
    type: 'movie',
  },
];

export const DEFAULT_MOCK_REVIEWS: Review[] = [
  {
    id: '64f100000000000000000001',
    movieId: '64f000000000000000000001',
    userId: 'usr_0001',
    userName: 'Alice Smith',
    rating: 4,
    comment: 'A very compelling watch with standout lead performances.',
    date: '2024-03-10T00:01:43Z',
    source: null,
  },
  {
    id: '64f100000000000000000002',
    movieId: '64f000000000000000000001',
    userId: 'usr_0002',
    userName: 'Bruno Diaz',
    rating: 5,
    comment: 'Visual sci-fi masterpiece.',
    date: '2025-06-02T17:57:32Z',
    source: 'user',
  },
  {
    id: '64f100000000000000000003',
    movieId: '64f000000000000000000001',
    userId: 'usr_0003',
    userName: 'Carla Gomez',
    rating: 3,
    comment: 'Atmospheric and slow-paced.',
    date: '2024-11-15T12:00:00Z',
    source: null,
  },
  {
    id: '64f100000000000000000004',
    movieId: '64f000000000000000000002',
    userId: 'usr_0004',
    userName: 'Diego Ruiz',
    rating: 5,
    comment: 'Incredible score and emotional core.',
    date: '2025-01-20T10:00:00Z',
    source: null,
  },
];

export const DEFAULT_MOCK_USERS: User[] = [
  { id: 'usr_0001', displayName: 'Alice Smith' },
  { id: 'usr_0002', displayName: 'Bruno Diaz' },
  { id: 'usr_0003', displayName: 'Carla Gomez' },
  { id: 'usr_0004', displayName: 'Diego Ruiz' },
  { id: 'usr_0005', displayName: 'Elena Paz' },
  { id: 'usr_0006', displayName: 'Facundo Vera' },
  { id: 'usr_0007', displayName: 'Gabriela Nunez' },
  { id: 'usr_0008', displayName: 'Hernan Soto' },
  { id: 'usr_0009', displayName: 'Irene Castro' },
  { id: 'usr_0010', displayName: 'Julia Mendez' },
];

export interface MockRepositoryClientOptions {
  movies?: MovieDetail[];
  reviews?: Review[];
  users?: User[];
  healthy?: boolean;
}

function toMovieSummary(movie: MovieDetail): MovieSummary {
  return {
    id: movie.id,
    title: movie.title,
    year: movie.year,
    runtime: movie.runtime,
    genres: [...movie.genres],
    directors: [...movie.directors],
    cast: [...movie.cast],
    plot: movie.plot,
    fullplot: movie.fullplot,
    poster: movie.poster,
    imdb: movie.imdb ? { rating: movie.imdb.rating, votes: movie.imdb.votes } : null,
    released: movie.released,
    rated: movie.rated,
  };
}

function buildPage<T>(items: T[], page: number, limit: number): PageResult<T> {
  const total = items.length;
  const totalPages = total === 0 ? 0 : Math.ceil(total / limit);
  const start = (page - 1) * limit;
  const sliced = items.slice(start, start + limit);

  return {
    items: sliced,
    page,
    limit,
    total,
    totalPages,
    hasNextPage: page < totalPages,
    hasPrevPage: page > 1 && totalPages > 0,
  };
}

function assertObjectId(value: string, fieldName: string): void {
  if (!OBJECT_ID_REGEX.test(value)) {
    throw badRequest(
      `El campo '${fieldName}' debe ser un ObjectId hexadecimal de 24 caracteres.`,
      'BAD_USER_INPUT',
    );
  }
}

function compareReviewDateDesc(a: Review, b: Review): number {
  const timeA = a.date ? Date.parse(a.date) : Number.NEGATIVE_INFINITY;
  const timeB = b.date ? Date.parse(b.date) : Number.NEGATIVE_INFINITY;
  if (timeA !== timeB) {
    return timeB - timeA;
  }
  return b.id.localeCompare(a.id);
}

export class MockRepositoryClient implements RepositoryClient {
  private readonly movies: MovieDetail[];
  private readonly reviews: Review[];
  private readonly users: User[];
  private healthy: boolean;

  constructor(options: MockRepositoryClientOptions = {}) {
    this.movies = options.movies ?? DEFAULT_MOCK_MOVIES;
    this.reviews = options.reviews ?? DEFAULT_MOCK_REVIEWS;
    this.users = options.users ?? DEFAULT_MOCK_USERS;
    this.healthy = options.healthy ?? true;
  }

  setHealthy(healthy: boolean): void {
    this.healthy = healthy;
  }

  checkHealth(): Promise<boolean> {
    return Promise.resolve(this.healthy);
  }

  listMovies(params: ListMoviesParams): Promise<PageResult<MovieSummary>> {
    const query = params.q?.trim().toLowerCase() ?? '';
    const singleGenre = params.genre?.trim() ?? '';
    const multiGenres = (params.genres ?? []).map((g) => g.trim()).filter(Boolean);

    const filtered = this.movies
      .filter((movie) => {
        if (query && !movie.title.toLowerCase().includes(query)) {
          return false;
        }
        if (singleGenre && !movie.genres.includes(singleGenre)) {
          return false;
        }
        if (multiGenres.length > 0 && !movie.genres.some((g) => multiGenres.includes(g))) {
          return false;
        }
        return true;
      })
      .sort((a, b) => a.title.localeCompare(b.title) || a.id.localeCompare(b.id))
      .map(toMovieSummary);

    return Promise.resolve(buildPage(filtered, params.page, params.limit));
  }

  getMovieById(id: string): Promise<MovieDetail | null> {
    try {
      assertObjectId(id, 'id');
    } catch (error) {
      return Promise.reject(error instanceof Error ? error : new Error(String(error)));
    }
    const movie = this.movies.find((item) => item.id === id) ?? null;
    return Promise.resolve(movie ? { ...movie } : null);
  }

  getMovieReviews(params: GetMovieReviewsParams): Promise<GetMovieReviewsResult> {
    try {
      assertObjectId(params.movieId, 'movieId');
    } catch (error) {
      return Promise.reject(error instanceof Error ? error : new Error(String(error)));
    }
    const movieExists = this.movies.some((item) => item.id === params.movieId);
    const matching = this.reviews
      .filter((review) => review.movieId === params.movieId)
      .sort(compareReviewDateDesc);

    return Promise.resolve({
      movieExists,
      reviews: buildPage(matching, params.page, params.limit),
    });
  }

  listUsers(params: ListUsersParams): Promise<UsersResponse> {
    const query = params.q?.trim().toLowerCase() ?? '';
    const matching = this.users
      .filter((user) => {
        if (!query) return true;
        return (
          user.id.toLowerCase().includes(query) || user.displayName.toLowerCase().includes(query)
        );
      })
      .sort((a, b) => a.id.localeCompare(b.id));

    return Promise.resolve({
      items: matching.slice(0, params.limit).map((user) => ({ ...user })),
      total: matching.length,
    });
  }

  getUserReviews(params: GetUserReviewsParams): Promise<UserReview[]> {
    const items = this.reviews
      .filter(
        (review) =>
          review.userId === params.userId &&
          review.rating !== null &&
          review.rating >= params.minRating,
      )
      .flatMap((review) => {
        const movie = this.movies.find((item) => item.id === review.movieId);
        return movie ? [{ ...review, movieTitle: movie.title }] : [];
      })
      .sort((a, b) => (b.rating ?? 0) - (a.rating ?? 0) || compareReviewDateDesc(a, b))
      .slice(0, params.limit);

    return Promise.resolve(items);
  }
}
