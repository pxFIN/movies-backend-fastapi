from sqlalchemy.orm import relationship
from fastapi import FastAPI, Depends, HTTPException, Query, Request
from sqlalchemy import create_engine, Column, Integer, String, asc, desc, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from pydantic import BaseModel, Field
from typing import Optional, List



# Create FastAPI app instance
app = FastAPI()


# Database setup 
DATABASE_URL = "sqlite:///./movies.db"
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# Movie Database model
class Movie(Base):
    __tablename__ = "movies"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, index=True)
    genre = Column(String, index=True)
    releaseYear = Column(Integer, index=True)
    director = Column(String, index=True)
    rating = Column(Integer, index=True)

    reviews = relationship("Review", back_populates="movie", cascade="all, delete-orphan")


# Review Database model
class Review(Base):
    __tablename__ = "reviews"

    id = Column(Integer, primary_key=True, index=True)
    movie_id = Column(Integer, ForeignKey("movies.id"), nullable=False)
    user_name = Column(String, nullable=False)
    rating = Column(Integer, nullable=False)
    review_text = Column(String, nullable=True)

    movie = relationship("Movie", back_populates="reviews")


# Create tables in database if empty
Base.metadata.create_all(bind=engine)


# Dependency to get the database session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Pydantic model for review create data
class ReviewCreate(BaseModel):
    user_name: str
    rating: int = Field(..., ge=1, le=10)
    review_text: Optional[str] = None

# Pydantic model for review response data
class ReviewResponse(ReviewCreate):
    id: int

    class Config:
        from_attributes = True

# Pydantic model for request data
class MovieCreate(BaseModel):
    title: str
    genre: str
    releaseYear: int
    director: str
    rating: int = Field(..., ge=1, le=10)


# Pydantic model for response data
class MovieResponse(BaseModel):
    id: int
    title: str
    genre: str
    releaseYear: int
    director: str
    rating: int
    reviews: List[ReviewResponse] = []

    class Config:
        from_attributes = True


# Pydantic model for search data
class MovieSearch(BaseModel):
    id: int
    title: str
    genre: str
    releaseYear: int
    director: str
    rating: int

    class Config:
        from_attributes = True



# API endpoint to get all movies
@app.get("/movies/", response_model=list[MovieResponse])
def get_movies(db: Session = Depends(get_db)):
    return db.query(Movie).all()

# API endpoint to get movie by ID
@app.get("/movies/{movie_id}", response_model=MovieResponse)
def get_movie_id(movie_id: int, db: Session = Depends(get_db)):
    db_item = db.query(Movie).filter(Movie.id == movie_id).first()
    if db_item is None:
        raise HTTPException(status_code=404, detail="Movie not found")
    return db_item

# API endpoint to create a movie
@app.post("/movies/", response_model=MovieResponse)
def create_movie(item: MovieCreate, db: Session = Depends(get_db)):
    db_item = Movie(**item.model_dump())
    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    return db_item

# API endpoint to update a movie by ID
# Endpoint needs all fields to be present
@app.put("/movies/{movie_id}", response_model=MovieResponse)
def update_movie(movie_id: int, movie: MovieCreate, db: Session = Depends(get_db)):
    db_movie = db.query(Movie).filter(Movie.id == movie_id).first()
    if not db_movie:
        raise HTTPException(status_code=404, detail="Movie not found")
    db_movie.title = movie.title
    db_movie.genre = movie.genre
    db_movie.releaseYear = movie.releaseYear
    db_movie.director = movie.director
    db_movie.rating = movie.rating
    db.commit()
    db.refresh(db_movie)
    return db_movie

# API endpoint to delete movie by ID
@app.delete("/movies/{movie_id}", response_model=MovieResponse)
def delete_movie_id(movie_id: int, db: Session = Depends(get_db)):
    db_movie = db.query(Movie).filter(Movie.id == movie_id).first()
    if db_movie is None:
        raise HTTPException(status_code=404, detail="Movie not found")
    db.delete(db_movie)
    db.commit()
    return db_movie

# API endpoint to search movies
@app.get("/movies/search/", response_model=List[MovieSearch])
def search_movies(
    request: Request,
    start: int = 0,
    limit: int = Query(10, le=100),
    order_by: Optional[str] = None,
    order_dir: Optional[str] = Query(
        "asc", 
        title="Order Direction",
        description="Specify the order of results: 'asc' for ascending, 'desc' for descending",
        enum=["asc", "desc"],
        example="asc"
    ),
    db: Session = Depends(get_db),
):
    query = db.query(Movie)

    # Convert URL query params into a dict
    filters = dict(request.query_params)

    # Remove params that aren't actual filters
    filters.pop("start", None)
    filters.pop("limit", None)
    filters.pop("order_by", None)
    filters.pop("order_dir", None)

    # Apply filters dynamically
    for field, value in filters.items():
        column = getattr(Movie, field, None)
        if not column:
            raise HTTPException(status_code=400, detail=f"Invalid filter field: {field}")
        if isinstance(value, str) and not value.isdigit():
            query = query.filter(column.ilike(f"%{value}%"))
        else:
            query = query.filter(column == value)

    # Sorting
    if order_by:
        column = getattr(Movie, order_by, None)
        if not column:
            raise HTTPException(status_code=400, detail=f"Invalid order_by field: {order_by}")
        query = query.order_by(asc(column) if order_dir == "asc" else desc(column))

    # Pagination
    return query.offset(start).limit(limit).all()

# API endpoint to to create review for a movie by ID
@app.post("/movies/reviews/{movie_id}", response_model=ReviewCreate)
def add_movie_review(movie_id: int, review: ReviewCreate, db: Session = Depends(get_db)):
    movie = db.query(Movie).filter(Movie.id == movie_id).first()
    if not movie:
        raise HTTPException(status_code=404, detail="Movie not found")

    db_review = Review(movie_id=movie_id, **review.model_dump())
    db.add(db_review)
    db.commit()
    db.refresh(db_review)
    return db_review

# API endpoint to get all reviews for a movie by ID
@app.get("/movies/review/{movie_id}", response_model=List[ReviewResponse])
def get_movie_review(movie_id: int, db: Session = Depends(get_db)):
    movie = db.query(Movie).filter(Movie.id == movie_id).first()
    if not movie:
        raise HTTPException(status_code=404, detail="Movie not found")
    
    reviews = db.query(Review).filter(Review.movie_id == movie_id).all()
    return reviews

if __name__ == "__main__":
    import uvicorn

    # Run the FastAPI application using Uvicorn
    # Host 127.0.0.1 only for local, 0.0.0.0 for external access
    uvicorn.run(app, host="127.0.0.1", port=8000)
