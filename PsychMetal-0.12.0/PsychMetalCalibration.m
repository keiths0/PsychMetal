function result = PsychMetalCalibration(action,varargin)
% Portable schema-1 setup profiles, SDR transfer data and flat-screen angles.
% p=PsychMetalCalibration('Create',[pixelWidth pixelHeight],[widthMm heightMm],distanceMm,options)
% options: name, notes, gamma (one/three values), or lut (Nx3 display values).
% p=PsychMetalCalibration('Load',path); PsychMetalCalibration('Save',p,path)
% px=PsychMetalCalibration('DegToPx',p,degrees,'x',false) % offset from center
% px=PsychMetalCalibration('DegToPx',p,degrees,'x',true)  % centered width/height
% deg=PsychMetalCalibration('PxToDeg',p,pixels,'x',false)
% result=PsychMetalCalibration('Apply',w,p) % explicit SDR only; checks dimensions
switch lower(action)
 case 'create'
  assert(numel(varargin)>=3&&numel(varargin)<=4,'Create takes pixelSize, sizeMm, distanceMm and optional options.');
  p=struct('schemaVersion',1,'name','','pixelSize',varargin{1},'sizeMm',varargin{2},...
      'distanceMm',varargin{3},'gamma',[],'lut',[],'notes','');
  if numel(varargin)==4
   o=varargin{4};assert(isstruct(o)&&isscalar(o),'Options must be a scalar struct.');
   names=fieldnames(o);allowed={'name','notes','gamma','lut'};
   for k=1:numel(names),assert(any(strcmp(names{k},allowed)),'Unknown profile option.');p.(names{k})=o.(names{k});end
  end
  result=validate(p);
 case 'validate'
  assert(numel(varargin)==1,'Validate takes a profile.');result=validate(varargin{1});
 case 'load'
  assert(numel(varargin)==1,'Load takes a path.');result=validate(jsondecode(fileread(varargin{1})));
 case 'save'
  assert(numel(varargin)==2,'Save takes a profile and new path.');p=validate(varargin{1});text=varargin{2};
  assert((ischar(text)&&isrow(text))||(isstring(text)&&isscalar(text)),'Path must be text.');path=char(text);
  assert(~any(path==0),'Path cannot contain NUL.');
  assert(~isempty(path),'Path must not be empty.');if path(1)~='/',path=fullfile(pwd,path);end
  folder=fileparts(path);temporary=tempname(folder);guard=onCleanup(@() removeTemporary(temporary));
  [fid,why]=fopen(temporary,'w','n','UTF-8');assert(fid>=0,why);closer=onCleanup(@() fclose(fid));
  written=fprintf(fid,'%s\n',jsonencode(p));assert(written>0,'Could not write profile.');clear closer
  % Atomic no-replace publication on macOS/POSIX, including concurrent writers.
  [status,why]=system(['/bin/link ' quote(temporary) ' ' quote(path) ' 2>&1']);
  assert(status==0,'Cannot create profile (destination may exist): %s',why);result=path;
 case {'degtopx','pxtodeg'}
  assert(numel(varargin)>=2&&numel(varargin)<=4,'Conversion takes profile, values, optional axis and extent flag.');
  p=validate(varargin{1});v=varargin{2};numeric(v,'values');axis='x';extent=false;
  if numel(varargin)>=3,axis=varargin{3};end
  if numel(varargin)>=4,extent=varargin{4};end
  assert(ischar(axis)&&any(strcmp(axis,{'x','y'})),'Axis must be x or y.');
  assert((islogical(extent)||isnumeric(extent))&&isreal(extent)&&isscalar(extent)&&any(extent==[0 1]),'Extent must be logical.');
  assert(~extent||all(v(:)>=0),'An extent cannot be negative.');
  i=1+strcmp(axis,'y');scale=p.pixelSize(i)/p.sizeMm(i);factor=1+double(extent);
  if strcmpi(action,'DegToPx')
   assert(all(abs(v(:))<90*factor),'Angles exceed the flat-screen projection range.');
   result=factor*p.distanceMm*tan(double(v)/factor*pi/180)*scale;
  else
   result=factor*atan(double(v)/(scale*p.distanceMm*factor))*180/pi;
  end
 case 'apply'
  assert(numel(varargin)==2,'Apply takes w and profile.');w=varargin{1};p=validate(varargin{2});
  d=PsychMetal('Diagnostic',w);assert(d.summary.bitDepth~=16,'SDR profiles cannot be applied to HDR sessions.');
  assert(isequal(double([d.summary.renderWidth d.summary.renderHeight]),p.pixelSize),'Profile dimensions do not match the render surface.');
  spec=p.gamma;if isempty(spec),spec=p.lut;end
  if ~isempty(spec),PsychMetal('Linearize',w,spec);end
  result=struct('profile',p,'transferApplied',~isempty(spec),'physicalMeasurementsVerified',false);
 otherwise,error('Unknown calibration action: %s',action);
end
end

function p=validate(p)
fields={'schemaVersion';'name';'pixelSize';'sizeMm';'distanceMm';'gamma';'lut';'notes'};
assert(isstruct(p)&&isscalar(p)&&isequal(sort(fieldnames(p)),sort(fields)),'Invalid calibration profile fields.');
assert(isnumeric(p.schemaVersion)&&isreal(p.schemaVersion)&&isscalar(p.schemaVersion)&&p.schemaVersion==1,'Unsupported calibration schema.');
assert(ischar(p.name)&&(isrow(p.name)||isempty(p.name))&&ischar(p.notes)&&(isrow(p.notes)||isempty(p.notes)),'Profile name/notes must be text.');
for key={'pixelSize','sizeMm'}
 name=key{1};a=p.(name);numeric(a,name);assert(isvector(a)&&numel(a)==2&&all(a(:)>0),'Size must contain two positive dimensions.');
 p.(name)=double(a(:)');
end
assert(all(p.pixelSize==fix(p.pixelSize)),'pixelSize must contain whole pixels.');
numeric(p.distanceMm,'distanceMm');assert(isscalar(p.distanceMm)&&p.distanceMm>0,'distanceMm must be positive.');p.distanceMm=double(p.distanceMm);
numeric(p.gamma,'gamma');numeric(p.lut,'lut');assert(isempty(p.gamma)||isempty(p.lut),'Use gamma or lut, not both.');
if ~isempty(p.gamma)
 assert(isvector(p.gamma)&&any(numel(p.gamma)==[1 3])&&all(p.gamma(:)>=.05)&&all(p.gamma(:)<=20),'Invalid gamma.');p.gamma=double(p.gamma(:)');
end
if ~isempty(p.lut)
 assert(ismatrix(p.lut)&&size(p.lut,2)==3&&size(p.lut,1)>=2&&size(p.lut,1)<=4096,'lut must be Nx3, N from 2 to 4096.');
 assert(all(p.lut(:)>=0)&&all(p.lut(:)<=1)&&all(all(diff(p.lut,1,1)>=0)),'lut must be nondecreasing and in 0..1.');p.lut=double(p.lut);
end
end
function numeric(a,name)
assert(isnumeric(a)&&isreal(a)&&~issparse(a)&&all(isfinite(a(:))),'%s must contain finite real numbers.',name);
end
function removeTemporary(path)
if exist(path,'file'),delete(path);end
end
function s=quote(s)
a=char(39);s=[a strrep(s,a,[a char(34) a char(34) a]) a];
end
