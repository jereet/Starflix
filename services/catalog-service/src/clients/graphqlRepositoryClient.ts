import type { AppConfig } from '../config/env.js';
import { badRequest, notFound, serviceUnavailable } from '../errors/httpErrors.js';
import type {
  MovieDetail,
  MovieSummary,
  Review,
  UserReview,
  UsersResponse,
} from '../schemas/contracts.js';
import type {
  GetMovieReviewsParams,
  GetMovieReviewsResult,
  GetUserReviewsParams,
  ListMoviesParams,
  ListUsersParams,
  PageResult,
  RepositoryClient,
} from './repositoryClient.js';

interface GraphqlErrorItem {
  message?: string;
  extensions?: {
    code?: string;
  };
}

interface GraphqlResponse<TData> {
  data?: TData | null;
  errors?: GraphqlErrorItem[];
}

interface CatalogMoviesQueryData {
  movies: PageResult<MovieSummary>;
}

interface MovieDetailQueryData {
  movie: MovieDetail | null;
}

interface MovieReviewsQueryData {
  movie: { id: string } | null;
  reviewsByMovie: PageResult<Review>;
}

interface UsersQueryData {
  users: UsersResponse;
}

interface UserReviewsQueryData {
  reviewsByUser: UserReview[];
}

const LIST_MOVIES_QUERY = `
  query CatalogMovies($page: Int!, $limit: Int!, $q: String, $genre: String, $genres: [String!]) {
    movies(page: $page, limit: $limit, q: $q, genre: $genre, genres: $genres) {
      items {
        id
        title
        year
        runtime
        genres
        directors
        cast
        plot
        fullplot
        poster
        imdb {
          rating
          votes
        }
        released
        rated
      }
      page
      limit
      total
      totalPages
      hasNextPage
      hasPrevPage
    }
  }
`;

const GET_MOVIE_BY_ID_QUERY = `
  query CatalogMovieDetail($id: ID!) {
    movie(id: $id) {
      id
      title
      year
      runtime
      genres
      directors
      cast
      writers
      languages
      countries
      plot
      fullplot
      poster
      imdb {
        rating
        votes
        id
      }
      awards {
        wins
        nominations
        text
      }
      metacritic
      rated
      released
      type
    }
  }
`;

const GET_MOVIE_REVIEWS_QUERY = `
  query CatalogMovieReviews($movieId: ID!, $page: Int!, $limit: Int!) {
    movie(id: $movieId) {
      id
    }
    reviewsByMovie(movieId: $movieId, page: $page, limit: $limit) {
      items {
        id
        movieId
        userId
        userName
        rating
        comment
        date
        source
      }
      page
      limit
      total
      totalPages
      hasNextPage
      hasPrevPage
    }
  }
`;

const LIST_USERS_QUERY = `
  query CatalogUsers($q: String, $limit: Int!) {
    users(q: $q, limit: $limit) {
      items {
        id
        displayName
      }
      total
    }
  }
`;

const GET_USER_REVIEWS_QUERY = `
  query CatalogUserReviews($userId: ID!, $minRating: Int!, $limit: Int!) {
    reviewsByUser(userId: $userId, minRating: $minRating, limit: $limit) {
      id
      movieId
      movieTitle
      userId
      userName
      rating
      comment
      date
      source
    }
  }
`;

const REPOSITORY_UNAVAILABLE_MESSAGE = 'El servicio repository no está disponible.';

export class GraphqlRepositoryClient implements RepositoryClient {
  private readonly baseUrl: string;
  private readonly timeoutMs: number;

  constructor(config: Pick<AppConfig, 'REPOSITORY_URL' | 'REPOSITORY_TIMEOUT_MS'>) {
    this.baseUrl = config.REPOSITORY_URL;
    this.timeoutMs = config.REPOSITORY_TIMEOUT_MS;
  }

  async checkHealth(): Promise<boolean> {
    try {
      const response = await fetch(`${this.baseUrl}/health`, {
        method: 'GET',
        headers: { Accept: 'application/json' },
        signal: AbortSignal.timeout(this.timeoutMs),
      });
      return response.ok;
    } catch {
      return false;
    }
  }

  async listMovies(params: ListMoviesParams): Promise<PageResult<MovieSummary>> {
    const data = await this.executeGraphql<CatalogMoviesQueryData>(LIST_MOVIES_QUERY, {
      page: params.page,
      limit: params.limit,
      q: params.q ?? null,
      genre: params.genre ?? null,
      genres: params.genres && params.genres.length > 0 ? params.genres : null,
    });

    return data.movies;
  }

  async getMovieById(id: string): Promise<MovieDetail | null> {
    const data = await this.executeGraphql<MovieDetailQueryData>(GET_MOVIE_BY_ID_QUERY, {
      id,
    });

    return data.movie;
  }

  async getMovieReviews(params: GetMovieReviewsParams): Promise<GetMovieReviewsResult> {
    const data = await this.executeGraphql<MovieReviewsQueryData>(GET_MOVIE_REVIEWS_QUERY, {
      movieId: params.movieId,
      page: params.page,
      limit: params.limit,
    });

    return {
      movieExists: data.movie !== null,
      reviews: data.reviewsByMovie,
    };
  }

  async listUsers(params: ListUsersParams): Promise<UsersResponse> {
    const data = await this.executeGraphql<UsersQueryData>(LIST_USERS_QUERY, {
      q: params.q ?? null,
      limit: params.limit,
    });

    return data.users;
  }

  async getUserReviews(params: GetUserReviewsParams): Promise<UserReview[]> {
    const data = await this.executeGraphql<UserReviewsQueryData>(GET_USER_REVIEWS_QUERY, {
      userId: params.userId,
      minRating: params.minRating,
      limit: params.limit,
    });

    return data.reviewsByUser;
  }

  private async executeGraphql<TData>(
    query: string,
    variables: Record<string, unknown>,
  ): Promise<TData> {
    let response: Response;
    try {
      response = await fetch(`${this.baseUrl}/internal/graphql`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'application/json',
        },
        body: JSON.stringify({ query, variables }),
        signal: AbortSignal.timeout(this.timeoutMs),
      });
    } catch {
      throw serviceUnavailable(REPOSITORY_UNAVAILABLE_MESSAGE, 'REPOSITORY_UNAVAILABLE');
    }

    if (!response.ok) {
      throw serviceUnavailable(REPOSITORY_UNAVAILABLE_MESSAGE, 'REPOSITORY_UNAVAILABLE');
    }

    let payload: GraphqlResponse<TData>;
    try {
      payload = (await response.json()) as GraphqlResponse<TData>;
    } catch {
      throw serviceUnavailable(REPOSITORY_UNAVAILABLE_MESSAGE, 'REPOSITORY_UNAVAILABLE');
    }

    if (Array.isArray(payload.errors) && payload.errors.length > 0) {
      const firstError = payload.errors[0];
      const code = firstError?.extensions?.code;
      const message = firstError?.message?.trim() || 'Error en la consulta al repositorio.';

      if (code === 'BAD_USER_INPUT') {
        throw badRequest(message, 'BAD_USER_INPUT');
      }
      if (code === 'NOT_FOUND') {
        throw notFound(message, 'NOT_FOUND');
      }
      throw serviceUnavailable(REPOSITORY_UNAVAILABLE_MESSAGE, 'REPOSITORY_UNAVAILABLE');
    }

    if (payload.data === undefined || payload.data === null) {
      throw serviceUnavailable(REPOSITORY_UNAVAILABLE_MESSAGE, 'REPOSITORY_UNAVAILABLE');
    }

    return payload.data;
  }
}
